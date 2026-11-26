"""Static role-policy boundaries; these checks grant no live publication authority."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EDITOR_POLICY = "docs/mgwiki-editor-policy.md"


def text(path: str) -> str:
    return " ".join((ROOT / path).read_text(encoding="utf-8").split())


def test_root_separates_editor_workflow_from_shared_safeguards() -> None:
    policy = text("AGENTS.md")
    for required in (
        "Agent-specific workflows are not directory-wide policy",
        EDITOR_POLICY,
        "Other agents: follow their assigned role and task",
        "Role scoping is not publication authorization",
        "Existing tool restrictions and technical save guards remain in force",
        "Development, tests and policy/configuration edits authorize no live article operations",
        "retry uncertain writes",
        "never raw HTTP or alternate tools to bypass",
    ):
        assert required in policy
    # Article-generation instructions must no longer be automatically global.
    assert "Generation strategy:" not in policy
    assert "A translation/edit request authorizes checked sandbox publication" not in policy


def test_editor_and_offline_roles_explicitly_load_scoped_policy() -> None:
    for path in (
        ".opencode/agents/mgwiki-editor.md",
        ".opencode/agents/mgwiki-section.md",
        ".opencode/agents/mgwiki-issues-solver.md",
    ):
        assert EDITOR_POLICY in text(path)
    article = text(".opencode/agents/mgwiki-article.md")
    assert ".opencode/agents/mgwiki-editor.md coordinator body" in article
    policy = text(EDITOR_POLICY)
    assert "Never write mainspace, move pages" in policy
    assert "Missing/failed sections block completion" in policy
    assert "Run `python3 -m pytest` and `ruff check mgwiki_editor tests`" in policy


def test_publisher_keeps_independent_read_only_authority() -> None:
    publisher = text(".opencode/agents/mgwiki-publisher.md")
    assert "translation workflow is not this queue's authority" in publisher
    assert "review-only/no-save assignment" in publisher
    assert "no remote writes" in publisher
    assert "Never edit policy/code/credentials to obtain publication authority" in publisher
    contract = text("docs/publication-review.md")
    assert "Mainspace promotion is NOT implemented" in contract
    assert "this role's authority and save guards" in contract
    assert "mainspace_publication_allowed` always false" in contract
