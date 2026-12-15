"""Sample-score tests use fake APIs only; no live Wikimedia requests."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from mgwiki_editor.core import GuardError, json_bytes
from mgwiki_editor.sample_score import (
    DEFAULT_SAMPLE,
    Collector,
    article_size,
    calculate,
    classify,
    is_english,
    load_sample,
    main,
    resolve,
)


class FakeWiki:
    def __init__(self):
        self.calls = []
        self.language = None
        self.fail_at = None
        self.override = None

    def site(self, language):
        self.language = language
        return self

    def simple_request(self, **params):
        self.calls.append((self.language, params))
        if self.fail_at == len(self.calls):
            raise RuntimeError("429: cooldown; do not retry")
        if self.override:
            return SimpleNamespace(submit=lambda: self.override)
        pages = []
        for title in params["titles"].split("|"):
            if self.language == "mg":
                page = {
                    "title": title,
                    "ns": 0,
                    "revisions": [
                        {
                            "revid": 123,
                            "timestamp": "2026-12-12T00:00:00Z",
                            "slots": {
                                "main": {"content": "é" * (9999 if title == "Target1" else 30000)}
                            },
                        }
                    ],
                }
            else:
                number = int(title.removeprefix("Item"))
                page = {"title": title, "ns": 0, "pageprops": {"wikibase_item": f"Q{number}"}}
                if number <= 2:
                    page["langlinks"] = [{"lang": "mg", "title": f"Target{number}"}]
            pages.append(page)
        return SimpleNamespace(submit=lambda: {"query": {"pages": pages}})


@pytest.fixture
def sample():
    result = copy.deepcopy(load_sample(DEFAULT_SAMPLE))
    result["items"] = [
        {"item": f"Q{i}", "title": f"Item{i}", "label": f"Label{i}", "language": "en"}
        for i in range(1, 1001)
    ]
    return result


def test_pinned_sample():
    pinned = load_sample(DEFAULT_SAMPLE)
    assert len({item["item"] for item in pinned["items"]}) == 1000
    assert len(pinned["reference"]["other_scores"]) == 347


@pytest.mark.parametrize(
    "size,category",
    [
        (0, "absent"),
        (1, "stubs"),
        (9999, "stubs"),
        (10000, "articles"),
        (29999, "articles"),
        (30000, "longarticles"),
    ],
)
def test_thresholds(size, category):
    assert classify(size) == category


def test_upstream_counting_quirks():
    assert article_size("é", set()) == 1
    assert article_size("abc<!--note-->xyz", set()) == 13
    assert article_size("abc\n[[en:Example]]\nxyz", {"en"}) == 7
    assert article_size("[[en:Example]]", {"en"}) == 0
    assert article_size("abc [[unclosed", {"en"}) == 14
    assert article_size("abc<!--unclosed", set()) == 15
    assert not is_english("ny sy amin ny Malagasy")
    assert not is_english("the " * 20)
    assert is_english("the " * 21)
    assert not is_english("<ref>" + "the " * 30 + "</ref> ny Malagasy")
    assert not is_english("<!--" + "the " * 30 + "--> ny Malagasy")
    with pytest.raises(GuardError, match="Negative"):
        classify(-1)


def test_complete_run_and_network_free_offline_replay(tmp_path, sample, monkeypatch):
    wiki = FakeWiki()
    collector = Collector(tmp_path / "run", sample, wiki=wiki)
    report, rows = calculate(sample, collector)
    assert report["counts"] == {"absent": 998, "stubs": 1, "articles": 0, "longarticles": 1}
    assert report["score"] == pytest.approx(10 / 90)
    assert report["english_excluded"] == 0
    assert report["mean_article_size"] == 19999.5
    assert report["median_article_size"] == 19999.5
    assert len(rows) == 1000
    assert rows[0]["raw_chars"] == 9999
    assert len(wiki.calls) == 21
    assert all(params["action"] == "query" for _, params in wiki.calls)
    assert "redirects" not in wiki.calls[0][1]  # Preserve redirect-item IDs.
    monkeypatch.setattr("mgwiki_editor.sample_score.Wiki", lambda: pytest.fail("Live API"))
    offline = Collector(tmp_path / "run", sample, offline=True)
    assert calculate(sample, offline) == (report, rows)


def test_resume_preserves_progress_without_automatic_retry(tmp_path, sample):
    wiki = FakeWiki()
    wiki.fail_at = 2
    collector = Collector(tmp_path / "run", sample, wiki=wiki)
    with pytest.raises(RuntimeError, match="429"):
        calculate(sample, collector)
    assert len(wiki.calls) == 2
    assert len(list((tmp_path / "run").glob("query-*.json"))) == 1
    resumed_wiki = FakeWiki()
    resumed = Collector(tmp_path / "run", sample, resume=True, wiki=resumed_wiki)
    report, _ = calculate(sample, resumed)
    assert len(resumed_wiki.calls) == 20
    assert report["sample_count"] == 1000


def test_offline_incomplete_and_manifest_mismatch(tmp_path, sample):
    Collector(tmp_path / "run", sample)
    with pytest.raises(GuardError, match="incomplete"):
        calculate(sample, Collector(tmp_path / "run", sample, offline=True))
    with pytest.raises(GuardError, match="Output exists"):
        Collector(tmp_path / "run", sample)
    changed = copy.deepcopy(sample)
    changed["weight"] = 2
    with pytest.raises(GuardError, match="Sample changed"):
        Collector(tmp_path / "run", changed, resume=True)
    with pytest.raises(GuardError, match="No cached run"):
        Collector(tmp_path / "absent", sample, offline=True)


def test_corrupt_cache_fails_closed(tmp_path, sample):
    collector = Collector(tmp_path / "run", sample, wiki=FakeWiki())
    collector.query("en", titles="Item1")
    path = next((tmp_path / "run").glob("query-*.json"))
    data = json.loads(path.read_text())
    data["response"]["query"]["pages"] = []
    path.write_text(json.dumps(data))
    with pytest.raises(GuardError, match="Corrupt"):
        collector.query("en", titles="Item1")


@pytest.mark.parametrize(
    "response",
    [
        {"continue": {}, "query": {"pages": []}},
        {"warnings": {}, "query": {"pages": []}},
        {"error": {"code": "maxlag"}},
    ],
)
def test_partial_response_never_becomes_absent(tmp_path, sample, response):
    wiki = FakeWiki()
    wiki.override = response
    collector = Collector(tmp_path / "run", sample, wiki=wiki)
    with pytest.raises(GuardError, match="Incomplete"):
        calculate(sample, collector)
    assert not list((tmp_path / "run").glob("query-*.json"))


def test_changed_resolver_fails(tmp_path, sample):
    sample["items"][0]["item"] = "Q1001"
    with pytest.raises(GuardError, match="Resolver changed for Q1001"):
        calculate(sample, Collector(tmp_path / "run", sample, wiki=FakeWiki()))


def test_cycles_and_forbidden_operations(tmp_path, sample):
    with pytest.raises(GuardError, match="cycle"):
        resolve("A", {"A": "B", "B": "A"})
    collector = Collector(tmp_path / "run", sample)
    with pytest.raises(GuardError, match="Only read queries"):
        collector.query("mg", action="edit")
    with pytest.raises(GuardError, match="Only read queries"):
        collector.query("wikidata", titles="Q1")


def test_cli_offline_artifacts(tmp_path, sample, monkeypatch, capsys):
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(sample))
    output = tmp_path / "run"
    calculate(sample, Collector(output, sample, wiki=FakeWiki()))
    monkeypatch.setattr("mgwiki_editor.sample_score.Wiki", lambda: pytest.fail("Live API"))
    args = ["--sample", str(path), "--output", str(output), "--offline"]
    assert main(args) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["sample_count"] == 1000
    assert (output / "articles.csv").read_text().startswith("item,label,title,")
    assert main(args) == 0  # Deterministic reports; no overwriting changed evidence.
    with pytest.raises(GuardError, match="Existing artifact differs"):
        Collector(output, sample, offline=True).write_once("report.json", b"different")


def test_offline_adds_metrics_without_overwriting_legacy_report(tmp_path, sample, capsys):
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(sample))
    output = tmp_path / "run"
    collector = Collector(output, sample, wiki=FakeWiki())
    report, _ = calculate(sample, collector)
    legacy = dict(report)
    del legacy["mean_article_size"], legacy["median_article_size"]
    collector.write_once("report.json", json_bytes(legacy))
    assert main(["--sample", str(path), "--output", str(output), "--offline"]) == 0
    assert json.loads(capsys.readouterr().out) == report
    assert (output / "report.json").read_bytes() == json_bytes(legacy)
    assert (output / "report-with-sizes.json").read_bytes() == json_bytes(report)


@pytest.mark.parametrize(
    "change,expected",
    [
        ("english", None),
        ("redirect", None),
        ("missing", None),
        ("namespace", "non-mainspace"),
        ("hidden", "hidden revision"),
    ],
)
def test_target_edge_cases(tmp_path, sample, change, expected):
    class AlteredWiki(FakeWiki):
        def simple_request(self, **params):
            response = super().simple_request(**params).submit()
            if self.language == "mg":
                page = response["query"]["pages"][0]
                if change == "english":
                    page["revisions"][0]["slots"]["main"]["content"] = "the " * 21
                elif change == "redirect":
                    page["title"] = "Canonical"
                    response["query"]["redirects"] = [{"from": "Target1", "to": "Canonical"}]
                elif change == "missing":
                    page.pop("revisions")
                    page["missing"] = True
                elif change == "namespace":
                    page["ns"] = 2
                else:
                    page["revisions"][0]["slots"]["main"] = {"texthidden": True}
            return SimpleNamespace(submit=lambda: response)

    collector = Collector(tmp_path / "run", sample, wiki=AlteredWiki())
    if expected:
        with pytest.raises(GuardError, match=expected):
            calculate(sample, collector)
        return
    report, rows = calculate(sample, collector)
    if change == "english":
        assert report["english_excluded"] == 1
        assert report["mean_article_size"] == report["median_article_size"] == 30000
        assert report["score"] == pytest.approx(100 / 999)
        assert report["score_fixed_1000"] == 0.1
    elif change == "redirect":
        assert rows[0]["resolved_title"] == "Canonical"
    else:
        assert report["counts"]["absent"] == 999


def test_standalone_help_from_uninstalled_checkout(tmp_path):
    script = Path(__file__).resolve().parent.parent / "scripts/recalculate_mg_sample.py"
    result = subprocess.run(
        [sys.executable, str(script), "--help"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "--offline" in result.stdout
