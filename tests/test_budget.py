"""Budgeted work: fake wiki boundaries, progress metric, scoped editorial checks."""

import json
from types import SimpleNamespace

import pytest

from mgwiki_editor import cli, core
from mgwiki_editor.budget import change_report, empty_headings, execution_report, source_section
from mgwiki_editor.sample_score import DEFAULT_SAMPLE, article_size, load_sample


def test_progress_metric_and_goals():
    original = "Ô\n<!--hidden-->\n[[en:Water]]\n"
    draft = "Ôra\n<!--different-->\n[[en:Clock]]\n"
    state = {
        "existing": {"text": original, "revision_id": 7},
        "character_limits": {
            "max_size_increase": 2,
            "max_total_size": 100,
            "min_total_size": 50,
            "target_total_size": 40,
        },
    }
    report = core.character_budget(state, draft)
    languages = set(load_sample(DEFAULT_SAMPLE)["interwiki_languages"])
    assert report["original_size"] == article_size(original, languages) != len(original)
    assert report["final_size"] == article_size(draft, languages) != len(draft)
    assert report["character_increase"] == 2
    assert report["fits"] and report["stop_expansion"]
    assert not report["compliance"]["min_total_size"]
    assert "target_below_minimum" in report["conflicts"]
    assert not core.character_budget(state, draft + "x")["fits"]


def test_deltas_and_empty_sections():
    before = "Lead\n== A ==\n[[Old]]<ref>Original</ref>\n"
    extra = "Long enough to repeat this complete sentence.\n"
    after = before + "== B ==\n[[New|Label]]<ref>Added</ref>\n" + extra * 2
    delta = change_report(before, after)
    assert delta["changed_sections"] == ["B"]
    assert delta["added_links"] == [("New", "Label")]
    assert delta["added_references"] == ["<ref>Added</ref>"]
    assert delta["duplicate_line_candidates"] == [extra.strip()]
    assert empty_headings("== A ==\n=== B ===\nBody\n== C ==\n<!--hidden-->") == {"C": 1}


@pytest.fixture
def scoped(tmp_path, monkeypatch):
    """Use actual guarded methods with no external transport."""
    monkeypatch.chdir(tmp_path)
    calls = []

    def request(**args):
        calls.append(args)
        if args["action"] == "query":
            payload = {"query": {"pages": [{"ns": 0, "title": "Water", "lastrevid": 23}]}}
        else:
            assert args["oldid"] == 23
            page = {"revid": 23, "title": "Water"}
            if "section" in args:
                page["wikitext"] = {"0": "Lead", "1": "== A ==\nBody"}[args["section"]]
            else:
                page["sections"] = [
                    {"level": "2", "index": "1", "line": "A"},
                    {"level": "3", "index": "2", "line": "B"},
                    {"level": "2", "index": "3", "line": "C"},
                ]
            payload = {"parse": page}
        return SimpleNamespace(submit=lambda: payload)

    def snapshot(lang, name, **kwargs):
        assert lang == "mg"
        return {
            "language": lang,
            "title": name,
            "requested_title": name,
            "revision_id": None,
            "text": "",
            "sha256": core.digest(b""),
        }

    wiki = core.Wiki()
    monkeypatch.setattr(wiki, "snapshot", snapshot)
    monkeypatch.setattr(wiki, "site", lambda lang: SimpleNamespace(simple_request=request))
    monkeypatch.setattr(cli, "Wiki", lambda: wiki)
    return wiki, tmp_path / "runs" / "new", calls


def test_scoped_budget_and_cached_reads(scoped, capsys):
    wiki, path, calls = scoped
    assert (
        cli.main(
            [
                "init",
                "--source-lang",
                "en",
                "--source-title",
                "Water",
                "--article-title",
                "Rano",
                "--existing-title",
                "Rano",
                "--job",
                str(path),
                "--target_total_size",
                "4",
                "--min-total-size",
                "3",
            ]
        )
        == 0
    )
    report = json.loads(capsys.readouterr().out)["budget"]
    assert report["original_size"] == 0 and report["effective_cap"] is None
    assert report["token_consumption"] is None and not report["stop_expansion"]
    assert len(calls) == 2 and calls[-1]["section"] == "0"
    rows = source_section(wiki, path, None, False)["outline"]
    assert [row["index"] for row in rows] == [1, 3, 2]
    assert rows[-1]["parent"] == 1
    source_section(wiki, path, 1, False)
    source_section(wiki, path, 1, False)
    assert len(calls) == 4
    assert "budget-section-1.wiki" in core.artifact_hashes(path)
    (path / "draft.wiki").write_bytes(b"Rano")
    assert execution_report(path)["stop_expansion"]
    unchanged = execution_report(path, no_change=True)
    assert unchanged["original_size"] == unchanged["final_size"] == 0
    assert unchanged["character_increase"] == 0
    assert unchanged["translated_sections"] == []
    with pytest.raises(core.GuardError, match="Stop expansion"):
        source_section(wiki, path, 2, False)
    assert len(calls) == 4


def test_partial_lead_and_soft_conflict_review(scoped):
    wiki, path, _ = scoped
    core.initialize(
        wiki, path, "en", "Water", "Rano", "Rano", max_total_size=30, target_total_size=50
    )
    (path / "draft.wiki").write_bytes(b"'''Rano''' dia ranoka.")
    (path / "notes.wiki").write_bytes(b"Lead\nEvidence")
    review = dict.fromkeys(core.GATES + core.BUDGET_GATES, True)
    review.update(translated_sections=["lead"], lead_status="partial")
    core.write_json(path / "review.json", review)
    with pytest.raises(core.GuardError, match="quality_conflicts"):
        core.checked_draft(path)
    review["quality_conflicts"] = ["Complete lead and target exceed cap."]
    core.write_json(path / "review.json", review)
    assert core.checked_draft(path)
    usage = path / "usage.json"
    core.write_json(
        usage,
        [
            {
                "id": "test",
                "tokens": {
                    "input": 42,
                    "output": 5,
                    "reasoning": 1,
                    "cache": {"read": 0, "write": 0},
                },
            }
        ],
    )
    report = execution_report(path, usage=usage)
    assert report["token_consumption"]["input"] == 42
    assert report["translated_sections"] == ["lead"]
    assert report["fits"] and not report["compliance"]["target_total_size"]
    (path / "draft.wiki").write_bytes(b"'''Rano'''\n== Empty ==")
    with pytest.raises(core.GuardError, match="New empty section"):
        core.checked_draft(path)
