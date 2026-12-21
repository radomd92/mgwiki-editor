"""Offline doctrine regressions: missing labels/pages are not missing meaning."""

from pathlib import Path

import pytest

from mgwiki_editor.wikitext import convert_related_hatnotes

ROOT = Path(__file__).resolve().parents[1]


def text(path: str) -> str:
    """Normalize wrapping only; preserve policy wording for assertions."""
    return " ".join((ROOT / path).read_text(encoding="utf-8").split())


@pytest.mark.parametrize(
    "path",
    [
        "docs/mgwiki-editor-policy.md",
        "docs/edition-protocol.md",
        "docs/terminology-consistency.md",
        ".opencode/agents/mgwiki-editor.md",
        ".opencode/agents/mgwiki-article.md",
        ".opencode/agents/mgwiki-section.md",
        ".opencode/skills/mgwiki-style/SKILL.md",
        ".opencode/skills/mg-vocab/SKILL.md",
    ],
)
def test_roles_reference_shared_fallback_doctrine(path: str) -> None:
    """Worker and coordinator instructions must not contradict each other."""
    assert "docs/editorial-fallbacks.md" in text(path)


@pytest.mark.parametrize(
    "path",
    [
        "docs/mgwiki-editor-policy.md",
        "docs/edition-protocol.md",
        ".opencode/agents/mgwiki-article.md",
        ".opencode/agents/mgwiki-section.md",
        ".opencode/skills/mgwiki-style/SKILL.md",
    ],
)
def test_hatnotes_allow_source_faithful_red_links(path: str) -> None:
    """Local page existence is not a prerequisite for source navigation."""
    policy = text(path)
    assert "red link" in policy
    assert "existing page required" in policy
    assert "lahatsoratra antsipirihany" in policy
    assert "one call per verified Malagasy target" not in policy


def test_medical_missing_pronunciation_has_descriptive_fallback() -> None:
    """Do not force a new phonetic claim when accurate explanation is possible."""
    policy = text("docs/editorial-fallbacks.md")
    assert "This fallback applies to medical first mentions too" in policy
    assert "Do not invent pronunciation" in policy
    assert "User-supplied terms are article-specific terminology preferences" in policy
    assert "only from pinned simplified French IPA" in policy
    assert "checked English equivalent to write descriptive Malagasy" in policy
    assert "unresolved material meaning" in policy.lower()


def test_clinical_and_media_review_reuse_evidence_without_false_attestation() -> None:
    """Stop redundant research, not actual safety, copyright or save safeguards."""
    policy = text("docs/editorial-fallbacks.md")
    for required in (
        "Lack of independent paper access alone is not a blocker",
        "Concrete mismatched citations, dangerous advice",
        "Reuse pinned Wikimedia file/license/credit metadata",
        "Source hosting alone is not blanket permission",
        "Do not approve unknown rights or mark unperformed mandatory checks complete",
        "uncertain-save guards remain unchanged",
        "No mainspace publication, page moves or Wikidata edits",
    ):
        assert required in policy


def test_hatnote_translated_red_link_preserves_native_template_and_order() -> None:
    """An editorially accepted title does not require page creation or a network call."""
    mapping = {
        "Soil ecology": {"mg": "Ekôlôjian' ny tany", "exists": False},
        "Evolution of molluscs": {"mg": "Fivoaran' ny môloska", "exists": False},
    }
    rendered, ledger = convert_related_hatnotes(
        "{{Further|Soil ecology|Evolution of molluscs}}", mapping
    )
    assert rendered == (
        "{{lahatsoratra antsipirihany|Ekôlôjian' ny tany}}\n"
        "{{lahatsoratra antsipirihany|Fivoaran' ny môloska}}"
    )
    assert len(ledger) == 1
