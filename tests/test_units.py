import json

import pytest

from mgwiki_editor.archives import clean_citation_archives
from mgwiki_editor.cli import main
from mgwiki_editor.core import GuardError, lint_wikitext
from mgwiki_editor.packets import protect_citations
from mgwiki_editor.units import compact_reader, reconstruct, unit_plan
from mgwiki_editor.workflow import assemble_sections, check_units, plan_sections

CITE = "{{cite book|title=Anatomy|pages=[https://archive.org/b/1 1–9]|isbn=123}}"
REF = '<ref name="A" group="g">' + CITE + "</ref>"
REUSE = '<ref name="A" group="g" />'


def answers(plan, texts):
    return "\n".join(
        f"<!--MGUNIT:{u['id']}-->{t}" for u, t in zip(plan["units"], texts, strict=False)
    )


def test_round_trip_named_reuse_and_targeted_retry(tmp_path):
    src = "The volume may not exceed 15 ml." + REF + (" More." + REUSE) * 21
    (tmp_path / "source.wiki").write_text(src, encoding="utf-8")
    (tmp_path / "job.json").write_text('{"source":{"language":"en"}}')
    assert main(["sections-plan", "--job", str(tmp_path), "--units"]) == 0
    folder = tmp_path / "sections/00-lead"
    plan = json.loads((folder / "units.json").read_bytes())
    assert len(plan["units"]) == 22
    assert all("<ref" not in u["text"] for u in plan["units"])
    (folder / "notes.wiki").write_text("handoff")
    (folder / "vocabulary.json").write_text("[]")
    response = folder / "section.wiki"
    response.write_text(answers(plan, ["Volume 20 kg."] + ["Betsaka."] * 20))
    report = tmp_path / "report.json"
    assert main(["units-check", "--job", str(tmp_path), "--output", str(report)]) == 1
    result = json.loads(report.read_bytes())["sections"][0]
    assert result["retry"] == {plan["units"][-1]["id"]: ["missing"]}
    assert set(result["review"][plan["units"][0]["id"]]) == {
        "numbers",
        "units",
        "negation",
        "uncertainty",
    }
    with pytest.raises(GuardError, match="units-check"):
        assemble_sections(tmp_path)
    assert not (tmp_path / "assembly").exists()
    response.write_text(answers(plan, ["Mety tsy hihoatra ny 15 ml."] + ["Betsaka."] * 21))
    assert check_units(tmp_path)["retry_count"] == 0
    assemble_sections(tmp_path, clean_archives=True)
    out = (tmp_path / "assembly/draft.wiki").read_text(encoding="utf-8")
    assert (
        out
        == "Mety tsy hihoatra ny 15 ml."
        + REF.replace("[https://archive.org/b/1 1–9]", "1–9")
        + (" Betsaka." + REUSE) * 21
        + "\n"
    )
    assert (tmp_path / "source.wiki").read_text(encoding="utf-8") == src
    assert not (tmp_path / "review.json").exists()
    assert lint_wikitext(response.read_text())
    (folder / "units.json").write_text("{}")
    with pytest.raises(GuardError, match="unit plan changed"):
        check_units(tmp_path)


def test_structural_loss_and_memory_review():
    src = "[[Lung]] <math>x=3</math>." + REF + "\r\n\r\n[[File:X.jpg|thumb|Caption]]"
    worker, _ = protect_citations(src, automatic=True)
    plan = unit_plan(worker, "lead")
    assert plan is not None
    ans = answers(plan, ["[[Taova]].", "[[File:Y.jpg|thumb|Sary]]"])
    term = {"term": "Lung", "sense": "organ", "options": {"havokavoka": []}}
    out, info = reconstruct(plan, ans, terms=[term])
    assert out is None
    assert list(info["retry"].values()) == [["literal"], ["files"]]
    assert {"advisory_term": term} in info["review"][plan["units"][0]["id"]]
    with pytest.raises(GuardError, match="duplicate"):
        reconstruct(plan, ans + "\n" + ans)
    assert reconstruct(plan, answers(plan, [REUSE, "test"]))[0] is None
    exact = answers(plan, [u["text"] for u in plan["units"]])
    assert reconstruct(plan, exact)[0] == worker


def test_compact_roundtrip_and_wrong_source():
    text = "[[Page|" + "x" * 2500 + "]]\r\nNext." + REF + " Done."
    worker, _ = protect_citations(text, automatic=True)
    plan = unit_plan(worker, "test")
    reader = compact_reader(plan).decode()
    assert max(map(len, reader.splitlines())) < 1020
    response = "\n".join(x for x in reader.split("\n") if not x.startswith("0\t"))
    assert reconstruct(plan, response)[0] == worker
    with pytest.raises(GuardError):
        reconstruct(unit_plan(worker, "other"), response)
    for bad in (reader, response + "1\texcess", response + "3\texcess", response + "free text"):
        with pytest.raises(GuardError):
            reconstruct(plan, bad)


def test_compact_checkpoint_and_tamper(tmp_path, capsys):
    (tmp_path / "source.wiki").write_text(
        "First." + REF + " Second." + REUSE + " Third.", encoding="utf8"
    )
    plan_sections(tmp_path, mask_citations=True, units=True)
    folder = tmp_path / "sections/00-lead"
    view = folder / "units.tsv"
    header = view.read_bytes().splitlines()[0]
    response = folder / "section.wiki"
    response.write_bytes(header + b"\n1\tIray.\n3\tTelo.")
    baseline = tmp_path / "before.json"
    assert main(["units-check", "--job", str(tmp_path), "--output", str(baseline)]) == 1
    summary = json.loads(capsys.readouterr().out)["sections"][0]
    assert summary == {"section": "00-lead", "total": 3, "retry": {"2": ["missing"]}}
    response.write_bytes(response.read_bytes() + b"\n2\tRoa.")
    change = check_units(tmp_path, previous="before.json")["sections"][0]
    assert change["changed"] == [2] and change["adjacent"] == [1, 3]
    assert len(change["accepted_structure"]) == 3
    view.write_bytes(header)
    with pytest.raises(GuardError, match="Compact reader"):
        check_units(tmp_path)


def test_prose_footnotes_and_nested_refs_use_existing_flow():
    for text in ["Text." + REF + "<ref>Translate this too.</ref>", "[[File:X.jpg|Cap" + REF + "]]"]:
        assert unit_plan(protect_citations(text, automatic=True)[0], "lead") is None


def test_elision_exceptions():
    plan = unit_plan(protect_citations("Word." + REF, automatic=True)[0], "lead")
    for source, expected in [("amin'ny", "amin' ny"), ("«amin'ny»", "«amin'ny»")]:
        assert reconstruct(plan, answers(plan, [source]))[0].startswith(expected)


def test_archive_cleanup_retains_metadata_and_is_idempotent():
    url = "https://example.net/page"
    archive = "https://web.archive.org/web/20200101120000/" + url
    src = (
        "{{cite web|url=" + url + "|archive-url=" + archive + "|archive-date=2020"
        "|access-date=2021|title=Archive of A|url-access=subscription}}"
        "<ref>[" + archive + " Label]</ref><nowiki>[" + archive + " Literal]</nowiki>"
    )
    cleaned, changes = clean_citation_archives(src)
    assert len(changes) == 2
    assert cleaned == (
        "{{cite web|url=" + url + "|access-date=2021|title=Archive of A"
        "|url-access=subscription}}<ref>[" + url + " Label]</ref>"
        "<nowiki>[" + archive + " Literal]</nowiki>"
    )
    assert clean_citation_archives(cleaned) == (cleaned, [])
    assert lint_wikitext("http://archive.rubicon-foundation.org/6264")
    assert not lint_wikitext("https://archiveexample.org/a")
    with pytest.raises(GuardError, match="Ambiguous"):
        clean_citation_archives("{{cite web|url=x|url=y|archive-date=2020}}")


def test_units_fail_closed(tmp_path, monkeypatch):
    (tmp_path / "source.wiki").write_text("Hello" + REF, encoding="utf-8")
    with pytest.raises(GuardError):
        plan_sections(tmp_path, units=True)
    (tmp_path / "receipt.json").write_text("")
    with pytest.raises(GuardError, match="save-attempt"):
        check_units(tmp_path)
    monkeypatch.setenv("MGWIKI_BROKER_SOCKET", "missing")
    monkeypatch.setenv("MGWIKI_CAPABILITY_FILE", "missing")
    assert main(["units-check", "--job", str(tmp_path)]) == 1
