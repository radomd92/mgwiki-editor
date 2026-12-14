"""Offline reviewed-tip promotion and query; advisory memory only."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mgwiki_editor import cli
from mgwiki_editor.core import GuardError, digest
from mgwiki_editor.knowledge import knowledge_index, promote_memory, term_index


def entry(ident: str = "TM-test-tip", *, status: str = "reviewed", scope: str = "general") -> dict:
    return {
        "id": ident,
        "status": status,
        "scope": scope,
        "domain": "medicine",
        "source_language": "en",
        "target_language": "mg",
        "problem": "Acronym source is ambiguous.",
        "guidance": "Prefer the French form; keep English only when French uses it.",
        "evidence": ["notes.wiki"],
        "source_sections": ["02-treatment"],
    }


@pytest.fixture
def job(tmp_path: Path) -> Path:
    directory = tmp_path / "job"
    directory.mkdir()
    (directory / "notes.wiki").write_text("Evidence.\n", encoding="utf-8")
    return directory


def write_memory(job: Path, entries: list[dict]) -> Path:
    path = job / "translation-memory.json"
    path.write_text(json.dumps({"entries": entries}), encoding="utf-8")
    return path


def test_promote_reviewed_general_tip(job: Path, tmp_path: Path) -> None:
    memory = write_memory(job, [entry()])
    output = tmp_path / "shared"
    result = promote_memory(job, memory, output)
    assert result["status"] == "promoted"
    assert result["promoted"] == ["TM-test-tip"]
    stored = json.loads((output / "TM-test-tip.json").read_text(encoding="utf-8"))
    assert stored["guidance"].startswith("Prefer the French")
    assert stored["source_job"] == "job"
    assert stored["promoted_at"]


def test_candidate_and_article_scope_are_skipped(job: Path, tmp_path: Path) -> None:
    memory = write_memory(
        job,
        [entry("TM-candidate", status="candidate"), entry("TM-article", scope="article")],
    )
    result = promote_memory(job, memory, tmp_path / "shared")
    assert result["status"] == "nothing_to_promote"
    assert [row["id"] for row in result["skipped"]] == ["TM-candidate", "TM-article"]


def test_missing_evidence_blocks_promotion(job: Path, tmp_path: Path) -> None:
    broken = entry()
    broken["evidence"] = ["missing.json"]
    memory = write_memory(job, [broken])
    with pytest.raises(GuardError, match="evidence"):
        promote_memory(job, memory, tmp_path / "shared")


def test_memory_must_be_inside_job(job: Path, tmp_path: Path) -> None:
    outside = tmp_path / "outside.json"
    outside.write_text(json.dumps([entry()]), encoding="utf-8")
    with pytest.raises(GuardError, match="inside the job"):
        promote_memory(job, outside, tmp_path / "shared")


def test_duplicate_ids_are_rejected(job: Path) -> None:
    memory = write_memory(job, [entry(), entry()])
    with pytest.raises(GuardError, match="unique"):
        promote_memory(job, memory, job / "shared")


def test_index_filters_and_reports_invalid_files(job: Path, tmp_path: Path) -> None:
    root = tmp_path / "entries"
    root.mkdir()
    promote_memory(job, write_memory(job, [entry()]), root)
    (root / "broken.json").write_text("{", encoding="utf-8")
    result = knowledge_index(root, domain="medicine", query="french")
    assert result["match_count"] == 1
    assert result["entries"][0]["id"] == "TM-test-tip"
    assert result["invalid_entries"][0]["file"] == "broken.json"
    assert knowledge_index(root, domain="physics")["match_count"] == 0


def test_cli_promote_and_index(job: Path, tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    memory = write_memory(job, [entry()])
    output = tmp_path / "entries"
    assert (
        cli.main(
            [
                "knowledge-promote",
                "--job",
                str(job),
                "--memory",
                str(memory),
                "--output-dir",
                str(output),
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["status"] == "promoted"
    assert cli.main(["knowledge-index", "--root", str(output), "--query", "acronym"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["match_count"] == 1


def test_reviewed_term_reuse_preserves_senses_and_conflicts(job, tmp_path, capsys):
    base = {
        "source_language": "en",
        "domain": "medicine",
        "source_term": "cold",
        "status": "descriptive",
        "evidence_files": ["notes.wiki"],
    }
    vocab = job / "vocabulary.json"
    vocab.write_text(
        json.dumps(
            [
                dict(base, source_sense="illness", chosen_expression="sery"),
                dict(base, source_sense="temperature", chosen_expression="mangatsiaka"),
                dict(base, source_sense="illness", chosen_expression="other candidate"),
                dict(base, source_sense="unreviewed", chosen_expression="private"),
            ]
        )
    )
    memory = write_memory(
        job,
        [
            dict(
                entry(),
                vocabulary_indices=[0, 1, 2],
                reviewed_vocabulary_sha256=digest(vocab.read_bytes()),
            )
        ],
    )
    root = tmp_path / "shared"
    promote_memory(job, memory, root)
    terms = tmp_path / "terms.json"
    terms.write_text(json.dumps(["cold", "Cold", "cold"]))
    assert (
        cli.main(
            [
                "knowledge-index",
                "--root",
                str(root),
                "--terms",
                str(terms),
                "--domain",
                "medicine",
                "--language",
                "en",
            ]
        )
        == 0
    )
    result = json.loads(capsys.readouterr().out)
    assert result["missing"] == ["Cold"]
    illness, temperature = result["matches"]
    assert illness["conflict"] and len(illness["options"]) == 2
    assert not temperature["conflict"]
    assert "private" not in (root / "TM-test-tip.json").read_text()
    assert term_index(root, terms, "physics", "en")["matches"] == []
    assert term_index(root, terms, "medicine", "fr")["matches"] == []
    vocab.write_bytes(vocab.read_bytes() + b" ")
    with pytest.raises(GuardError, match="changed since review"):
        promote_memory(job, memory, tmp_path / "new")


def test_unresolved_sense_cannot_be_promoted(job, tmp_path):
    vocab = job / "vocabulary.json"
    vocab.write_text('[{"status":"unresolved","source_language":"en","domain":"medicine"}]')
    memory = write_memory(
        job,
        [
            dict(
                entry(),
                vocabulary_indices=[0],
                reviewed_vocabulary_sha256=digest(vocab.read_bytes()),
            )
        ],
    )
    with pytest.raises(GuardError, match="Ineligible"):
        promote_memory(job, memory, tmp_path / "shared")
