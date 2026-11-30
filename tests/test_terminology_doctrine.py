"""Offline documentation wiring checks, not automated language certification."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "path",
    [
        "docs/mgwiki-editor-policy.md",
        "docs/edition-protocol.md",
        ".opencode/skills/mg-vocab/SKILL.md",
        ".opencode/skills/mgwiki-style/SKILL.md",
        ".opencode/skills/mgwiki-style/references/manual-of-style.wiki",
        ".opencode/agents/mgwiki-section.md",
    ],
)
def test_terminology_contract_is_wired_into_active_instructions(path):
    text = (ROOT / path).read_text(encoding="utf-8")
    assert "docs/terminology-consistency.md" in text


def test_doctrine_keeps_sense_review_separate_from_matcher_and_authority():
    text = (ROOT / "docs/terminology-consistency.md").read_text(encoding="utf-8")
    for required in (
        "term-style-decisions.md",
        "Tranonkala",
        "Fiteny hindi-ordo",
        "angona` / `banky angona",
        "tahiry vonjimaika` / `tahiry maharitra",
        "ofisialy` from `ôfisialy",
        "not dictionary verification",
        "not a global blacklist",
        "exact observed spellings/variants",
        "location, actual wording, intended sense",
        "Unknown material meaning still blocks",
        "Preserve all exact-byte, revision, receipt, cooldown and sandbox guards",
    ):
        assert required in text
