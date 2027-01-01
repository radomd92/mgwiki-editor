"""Canonical fallback infobox: 30% right float, 5px spacing, 75% text, centered image."""

from __future__ import annotations

from pathlib import Path

import pytest

from mgwiki_editor import cli, core
from mgwiki_editor.core import lint_wikitext
from mgwiki_editor.infoboxes import candidate, uses_candidate

ROOT = Path(__file__).resolve().parents[1]
SNIPPET = (
    '{| class="infobox" style="width:30%; float:right; clear:right; '
    'margin:0 0 5px 5px; font-size:75%;"\n'
    "|-\n"
    '| colspan="2" style="text-align:center;" | '
    "[[File:Example.jpg|center|220px|alt=Ohatra|Sary ohatra]]\n"
    "|-\n"
    '! scope="row" | Anarana\n'
    "| Ohatra\n"
    "|}\n"
)


@pytest.mark.parametrize(
    "path",
    [
        ".opencode/skills/mgwiki-style/SKILL.md",
        ".opencode/skills/mgwiki-style/references/manual-of-style.wiki",
        ".opencode/agents/mgwiki-editor.md",
        ".opencode/agents/mgwiki-section.md",
        "docs/mgwiki-editor-policy.md",
        "docs/edition-protocol.md",
    ],
)
def test_fallback_infobox_policy_is_documented(path: str) -> None:
    text = " ".join((ROOT / path).read_text(encoding="utf-8").split())
    assert "infobox" in text.casefold()
    assert "30%" in text
    assert "75%" in text


def test_canonical_snippet_has_required_styles() -> None:
    assert "width:30%" in SNIPPET
    assert "float:right" in SNIPPET
    assert "margin:0 0 5px 5px" in SNIPPET
    assert "font-size:75%" in SNIPPET
    assert "text-align:center" in SNIPPET
    assert "|center|" in SNIPPET


def test_canonical_snippet_is_valid_wikitext() -> None:
    assert lint_wikitext(SNIPPET) == []


@pytest.mark.parametrize(
    "source, existing, expected",
    [
        ("{{Infobox country|name=Singapore}}", "{{Infobox Pays}}", "Infobox firenena"),
        ("{{Ficha de país}}", "", "Infobox firenena"),
        ("", "{{Infobox_pays}}", "Infobox firenena"),
        ("{{Infobox city}}", "{{Infobox Pays}}", "Infobox firenena"),
        ("", "{{Infobox other}}\n{{Infobox fiteny}}", "Infobox fiteny"),
        ("{{Infobox langue}}", "", "Infobox fiteny"),
        ("{{Infobox scientist}}", "", "Infobox olona"),
        ("{{Ficha de ciudad}}", "", "Infobox tanàna"),
        ("{{Infobox former country}}", "", None),
        ("<!-- {{Infobox country}} -->\n== Example ==\n{{Infobox country}}", "", None),
    ],
)
def test_local_infobox_selection(source, existing, expected):
    assert candidate(source, existing) == expected


@pytest.mark.parametrize("source,existing", [
    ("{{Infobox country}}", "{{Infobox Pays}}"),
    ("{{Infobox city}}", SNIPPET),
    ("Singapore", SNIPPET),
])
def test_singaporo_fallback_needs_direct_check(tmp_path, monkeypatch, source, existing):
    monkeypatch.chdir(tmp_path)
    job = tmp_path / "runs" / "singaporo"
    wiki = core.Wiki()

    def snapshot(lang, title, *, sandbox=False):
        text = "" if sandbox else source if lang == "en" else existing
        return {"text": text, "revision_id": 1 if text else None}

    monkeypatch.setattr(wiki, "snapshot", snapshot)
    state = core.initialize(wiki, job, "en", "Singapore", "Singaporo", "Singaporo")
    assert state["infobox_candidate"] == "Infobox firenena"
    core.write_json(job / "review.json", dict.fromkeys(core.GATES, True))
    (job / "notes.wiki").write_text("# Review\nInfobox Pays: redirect.\n")
    (job / "draft.wiki").write_text(SNIPPET)
    with pytest.raises(core.GuardError, match="Endrika:Infobox firenena"):
        core.checked_draft(job)
    (job / "notes.wiki").write_text("# Review\nInfobox firenena: missing in template.json\n")
    assert core.checked_draft(job) == SNIPPET
    (job / "notes.wiki").write_text("# Review\nVerified rendered local fields.\n")
    local = "{{infobox_firenena|anarana=Singaporo}}\n'''Singaporo''' dia firenena."
    (job / "draft.wiki").write_text(local)
    assert core.checked_draft(job) == local
    assert not uses_candidate("<!-- {{Infobox firenena}} -->", "Infobox firenena")


def test_template_info_cli(tmp_path, monkeypatch):
    titles = ["Endrika:Infobox firenena", "Endrika:Infobox Pays"]
    monkeypatch.setattr(core.Wiki, "template_metadata", lambda self, names: {"titles": names})
    output = tmp_path / "templates.json"
    args = ["template-info", "--title", titles[0], "--title", titles[1], "--output", str(output)]
    assert cli.main(args) == 0
    assert core.read_json(output)["titles"] == titles
