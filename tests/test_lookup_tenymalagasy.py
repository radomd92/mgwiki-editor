"""Local index lookup tests; no network or production database required."""

import importlib.util
import sqlite3
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "lookup_tenymalagasy.py"
spec = importlib.util.spec_from_file_location("lookup_tenymalagasy", SCRIPT)
lookup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lookup)


@pytest.fixture
def archive(tmp_path):
    path = tmp_path / "index.sqlite"
    with sqlite3.connect(path) as db:
        db.executescript("""
            CREATE TABLE pages (url TEXT PRIMARY KEY, fetched_at TEXT);
            CREATE TABLE entries (page_url TEXT, position INTEGER, word TEXT,
                word_url TEXT, malagasy_cell TEXT, english TEXT, french TEXT);
            INSERT INTO pages VALUES ('index', '2026-12-03');
            INSERT INTO entries VALUES ('index', 1, 'torazotra', 'https://example.test/a',
                'torazotra', '', 'gradient, gradien (un)');
            INSERT INTO entries VALUES ('index', 2, 'tanimbary', 'https://example.test/b',
                'tanimbary', 'ricefield', 'rizière');
            INSERT INTO entries VALUES ('index', 3, 'saha', 'https://example.test/c',
                'saha', 'field (a)', 'champ (un)');
        """)
    return path


def test_french_lookup_retains_pinned_rows_and_provenance(archive):
    result = lookup.lookup(archive, "gradient", "fr")
    assert result["total_matches"] == 1
    assert result["rows"][0]["word"] == "torazotra"
    assert result["rows"][0]["page_url"] == "index"
    assert len(result["database_sha256"]) == 64
    assert result["status"] == "source_attested_candidates_not_verified_senses"


def test_gloss_boundary_limit_and_missing_db(archive, tmp_path):
    assert [r["word"] for r in lookup.lookup(archive, "field", "en")["rows"]] == ["saha"]
    assert lookup.lookup(archive, "unknown", "en")["total_matches"] == 0
    with pytest.raises(FileNotFoundError):
        lookup.lookup(tmp_path / "absent.sqlite", "field", "en")
    with pytest.raises(ValueError):
        lookup.lookup(archive, "field", "en", limit=0)


def test_output_refuses_to_overwrite_existing_evidence(archive, tmp_path):
    out = tmp_path / "result.json"
    args = [
        "--database",
        str(archive),
        "--term",
        "gradient",
        "--language",
        "fr",
        "--output",
        str(out),
    ]
    lookup.main(args)
    assert '"total_matches": 1' in out.read_text(encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        lookup.main(args)
    assert exc.value.code == 1
