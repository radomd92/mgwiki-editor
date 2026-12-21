"""Offline transcription policy/audit regressions; not proof of pronunciation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mgwiki_editor import cli
from mgwiki_editor.core import GuardError, digest
from mgwiki_editor.french_transcription import render_french_ipa
from mgwiki_editor.transcription import audit_transcription

ROOT = Path(__file__).resolve().parents[1]
STYLE = ROOT / ".opencode/skills/mgwiki-style/SKILL.md"


def test_domain_acronym_rules_are_documented() -> None:
    text = " ".join(STYLE.read_text(encoding="utf-8").split())
    for required in (
        "Medical articles: use the French form of the same acronym",
        "if French also uses the English acronym, use the English one",
        "Government agencies: use the acronym current in the country's original "
        "or official language",
        "Computer science, mathematics and physics: use the English acronym",
        "European history and geography: for a Latin term, use the French form",
        "quotations, original titles, citation metadata, identifiers, link targets and filenames",
    ):
        assert required in text


def test_malagasy_transcription_spelling_rules_are_documented() -> None:
    text = " ".join(STYLE.read_text(encoding="utf-8").split())
    for required in (
        "No geminated consonants",
        "source /o/ sound is written `ô`",
        "source /u/ sound is written `o`",
        "transcription-audit --draft PATH",
        "Do not guess pronunciation",
    ):
        assert required in text


@pytest.mark.parametrize(
    "path",
    [
        "docs/mgwiki-editor-policy.md",
        ".opencode/agents/mgwiki-editor.md",
        "docs/edition-protocol.md",
        ".opencode/skills/mg-vocab/SKILL.md",
    ],
)
def test_roles_repeat_the_domain_and_transcription_rules(path: str) -> None:
    text = " ".join((ROOT / path).read_text(encoding="utf-8").split())
    assert "transcription-audit" in text
    assert "geminated consonants" in text
    assert "French" in text


@pytest.mark.parametrize(
    "path",
    [
        ".opencode/skills/mgwiki-style/SKILL.md",
        ".opencode/skills/mg-vocab/SKILL.md",
        "docs/mgwiki-editor-policy.md",
        ".opencode/agents/mgwiki-editor.md",
        "docs/edition-protocol.md",
        "docs/usage.md",
    ],
)
def test_medical_transcription_prefers_french_source(path: str) -> None:
    text = " ".join((ROOT / path).read_text(encoding="utf-8").split())
    assert "medical" in text.casefold()
    assert "French" in text
    assert "English" in text


def test_audit_reports_geminates_and_skips_protected_text(tmp_path: Path) -> None:
    draft = tmp_path / "draft.wiki"
    text = """'''Rosi''' dia mpilalao. Rossi koa no anarany. Ny "Baggio" sy ''football''.
Ny kommissiona no nanao izany; <ref>Mann (2001)</ref><references />
"""
    draft.write_text(text, encoding="utf-8")
    result = audit_transcription(draft)
    words = {finding["word"] for finding in result["findings"]}
    assert words == {"Rossi", "kommissiona"}
    assert result["draft_sha256"] == digest(text.encode("utf-8"))
    assert result["finding_count"] == len(result["findings"])
    assert any("ô" in check for check in result["manual_checks"])
    for finding in result["findings"]:
        assert finding["status"] == "review_required"
        assert finding["context"]


def test_cli_transcription_audit_returns_json(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    draft = tmp_path / "draft.wiki"
    draft.write_text("Ny kommissiona.\n", encoding="utf-8")
    assert cli.main(["transcription-audit", "--draft", str(draft)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["finding_count"] == 1
    assert result["findings"][0]["word"] == "kommissiona"


def test_cli_strict_transcription_audit_fails_on_candidates(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    draft = tmp_path / "draft.wiki"
    draft.write_text("Ny kommissiona.\n", encoding="utf-8")
    assert cli.main(["transcription-audit", "--draft", str(draft), "--strict"]) == 1
    assert json.loads(capsys.readouterr().out)["finding_count"] == 1


@pytest.mark.parametrize(
    ("ipa", "expression"),
    [
        ("/ku.ɑ̃.tik/", "koantika"),
        ("/u.ʁa.ni.ɔm/", "oraniôma"),
        ("ottik", "ôtika"),
        ("kɑ\u0303tik", "kantika"),
    ],
)
def test_simplified_french_ipa(ipa, expression):
    assert render_french_ipa(ipa)["expression"] == expression


@pytest.mark.parametrize("ipa", ["", "/liquid/", "k/ui", "/kəˈto/", "/i.o.a/", "/akta/"])
def test_transcriber_rejects_unsupported_input(ipa):
    with pytest.raises(GuardError):
        render_french_ipa(ipa)


def test_cli_resolves_memory_and_audits_inventory(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    memory = tmp_path / "data/translation-memory/entries"
    memory.mkdir(parents=True)
    name = "mg-history-dynastie-ruling-lineage.json"
    (memory / name).write_bytes((ROOT / "data/translation-memory/entries" / name).read_bytes())
    job = tmp_path / "runs/job"
    job.mkdir(parents=True)
    (job / "pronunciation.txt").write_text("Reviewed test evidence")
    inventory = {
        "terms": [
            {
                "source_language": "de",
                "source_term": "Dynastie",
                "domain": "history",
                "sense": "ruling lineage",
                "french": "dynastie",
                "evidence": ["pronunciation.txt"],
            },
            {
                "source_language": "de",
                "source_term": "Uran",
                "domain": "chemistry",
                "sense": "chemical element",
                "french": "uranium",
                "ipa": "/u.ʁa.ni.ɔm/",
                "evidence": ["pronunciation.txt"],
                "rejected_forms": ["uraniôma"],
            },
            {
                "source_language": "de",
                "source_term": "Beispiel",
                "domain": "test",
                "sense": "illustration",
                "method": "english-description",
                "english_gloss": "example",
                "expression": "ohatra",
                "evidence": ["pronunciation.txt"],
            },
        ],
        "proper_names": ["Marie Curie", "Paris", "Tanàna"],
        "name_exceptions": ["an' Tanàna"],
    }
    (job / "inventory.json").write_text(json.dumps(inventory))
    records = job / "records.json"
    assert (
        cli.main(
            [
                "transcribe",
                "--job",
                str(job),
                "--inventory",
                "inventory.json",
                "--output",
                str(records),
            ]
        )
        == 0
    )
    data = json.loads(records.read_bytes())
    assert data["terms"][0]["expression"] == "tarana-mpanjaka"
    assert data["terms"][1]["expression"] == "oraniôma"
    assert data["terms"][2]["expression"] == "ohatra"
    assert [row["method"] for row in data["terms"]] == [
        "memory",
        "french-ipa",
        "english-description",
    ]
    capsys.readouterr()

    draft = job / "draft.wiki"
    draft.write_text(
        "== Oraniôma ==\nOhatra ny tarana-mpanjaka. Tsy dinastia ny tranon' ny olona.\n"
        "Ny tranon' [[Marie Curie]] sy ny faritr'an' Paris; an' Tanàna.\n"
        "<ref>dinastia</ref> « uraniôma » an' i Paris.\n",
        encoding="utf-8",
    )
    args = [
        "transcription-audit",
        "--draft",
        str(draft),
        "--job",
        str(job),
        "--records",
        "records.json",
    ]
    assert cli.main([*args, "--strict"]) == 1
    audit = json.loads(capsys.readouterr().out)
    assert [(row["kind"], row["word"]) for row in audit["findings"]] == [
        ("rejected_form", "dinastia"),
        ("missing_name_particle", "tranon' Marie Curie"),
        ("missing_name_particle", "an' Paris"),
    ]

    (job / "pronunciation.txt").write_text("Changed evidence")
    assert cli.main(args) == 1
    assert "Stale transcription records" in capsys.readouterr().err
