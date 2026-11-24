"""Read-only publication discovery and agent contracts; no Wikipedia access."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

from mgwiki_editor import cli
from mgwiki_editor.core import ACCOUNT, PREFIX, GuardError, Wiki, digest, json_bytes
from mgwiki_editor.publication import publication_candidates

ROOT = Path(__file__).resolve().parents[1]


def contribution(revid=1, *, title=PREFIX + "Rano", ns=2):
    """Build one minimal, fixed-time API contribution."""
    return {"revid": revid, "title": title, "ns": ns, "timestamp": "2026-11-24T12:00:00Z"}


def response(rows, continuation=None):
    """Build a complete or continued API page."""
    result = {"query": {"usercontribs": rows}}
    if continuation is not None:
        result["continue"] = continuation
    return result


def discover(pages):
    """Fake only the gateway read boundary and retain request arguments."""
    pages = iter(pages)
    calls = []

    def fetch(limit, continuation):
        calls.append((limit, deepcopy(continuation)))
        return next(pages)

    return publication_candidates(SimpleNamespace(bot_contributions=fetch)), calls


def test_discovery_filters_after_scan_and_deduplicates_exact_titles():
    rows = [
        contribution(8),
        contribution(7, title="Rano", ns=0),
        contribution(6, title="Mpikambana:Other/Rano"),
        contribution(5),
        contribution(4, title="Mpikambana:Bot-Jagwar"),
        contribution(3, title=PREFIX + "Asma"),
        contribution(2, title=PREFIX + "Rano", ns=3),
    ]
    page = response(rows)
    result, calls = discover([page])
    assert calls == [(250, {})]
    assert result["contributions_scanned"] == 7
    assert result["candidate_count"] == 2
    assert [row["sandbox_title"] for row in result["candidates"]] == [
        PREFIX + "Rano",
        PREFIX + "Asma",
    ]
    first = result["candidates"][0]
    assert first["latest_bot_revision_id"] == 8
    assert first["contribution_count"] == 2
    assert first["status"] == "review_required"
    assert len(result["excluded"]) == 4
    assert result["responses"] == [page]
    assert result["response_sha256"] == digest(json_bytes([page]))
    assert result["mainspace_publication_allowed"] is False
    assert result["older_contributions_available"] is False
    assert "current page revisions" in result["limits"]


def test_pagination_stops_at_250_contributions_not_250_drafts():
    token = {"continue": "-||", "uccontinue": "next"}
    pages = [
        response([contribution(i, title="Rano", ns=0) for i in range(250, 150, -1)], token),
        response([contribution(i) for i in range(150, 0, -1)], {**token, "uccontinue": "older"}),
    ]
    result, calls = discover(pages)
    assert calls == [(250, {}), (150, token)]
    assert result["contributions_scanned"] == 250
    assert result["candidate_count"] == 1
    assert result["candidates"][0]["contribution_count"] == 150
    assert result["older_contributions_available"] is True


def test_empty_history_is_complete_without_candidates():
    result, calls = discover([response([])])
    assert calls == [(250, {})]
    assert result["contributions_scanned"] == result["candidate_count"] == 0
    assert result["candidates"] == []


def test_hidden_invalid_and_noncanonical_titles_record_exclusions():
    result, _ = discover(
        [
            response(
                [
                    {**contribution(4), "titlehidden": True},
                    contribution(3, title=PREFIX),
                    contribution(2, title=PREFIX + "Rano_madio"),
                    contribution(1, title=PREFIX + "User:Other"),
                ]
            )
        ]
    )
    assert result["candidates"] == []
    assert [row["reason"] for row in result["excluded"]] == [
        "hidden_contribution",
        "invalid_sandbox_title",
        "noncanonical_sandbox_title",
        "invalid_sandbox_title",
    ]


@pytest.mark.parametrize(
    "bad",
    [
        None,
        {},
        {"error": {"code": "maxlag"}},
        {"warnings": {}, "query": {"usercontribs": []}},
        {"query": {"usercontribs": {}}},
        response([None]),
        response([{**contribution(), "revid": True}]),
        response([{**contribution(), "revid": 0}]),
        response([{**contribution(), "timestamp": "badZ"}]),
        response([{**contribution(), "timestamp": "2026-11-24T12:00:00"}]),
        response([{**contribution(), "ns": True}]),
        response([{**contribution(), "title": None}]),
        response([contribution()] * 251),
        response([contribution(), contribution()]),
        response([contribution()], {"uccontinue": "missing generic token"}),
        response([contribution()], {"continue": "-||", "uccontinue": "next", "action": "edit"}),
        response([contribution()], {"continue": "-||", "uccontinue": ""}),
        response([], {"continue": "-||", "uccontinue": "next"}),
    ],
)
def test_malformed_or_failed_response_never_returns_partial_queue(bad):
    with pytest.raises(GuardError):
        discover([bad])


def test_repeated_continuation_never_loops():
    token = {"continue": "-||", "uccontinue": "next"}
    with pytest.raises(GuardError, match="Repeated contribution continuation"):
        discover([response([contribution(2)], token), response([contribution(1)], token)])


def test_repeated_revision_across_pages_is_incomplete():
    token = {"continue": "-||", "uccontinue": "next"}
    with pytest.raises(GuardError, match="repeated contribution revision"):
        discover([response([contribution()], token), response([contribution()])])


def test_newest_first_order_is_required_across_pages():
    token = {"continue": "-||", "uccontinue": "next"}
    older = {**contribution(2), "timestamp": "2026-11-23T12:00:00Z"}
    with pytest.raises(GuardError, match="not newest-first"):
        discover([response([older], token), response([contribution(1)])])


def test_transport_failure_does_not_return_partial_success():
    def fail(*args):
        raise OSError("offline")

    with pytest.raises(OSError, match="offline"):
        publication_candidates(SimpleNamespace(bot_contributions=fail))


def test_gateway_uses_fixed_account_site_and_read_only_query(monkeypatch):
    wiki = Wiki()
    calls = []
    token = {"continue": "-||", "uccontinue": "next"}
    result = response([])

    def request(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(submit=lambda: result)

    def site(language):
        assert language == "mg"
        return SimpleNamespace(simple_request=request)

    monkeypatch.setattr(wiki, "site", site)
    assert wiki.bot_contributions(123, token) is result
    assert calls == [
        {
            "action": "query",
            "list": "usercontribs",
            "ucuser": ACCOUNT,
            "ucdir": "older",
            "uclimit": 123,
            "ucprop": "ids|title|timestamp",
            "formatversion": 2,
            **token,
        }
    ]
    assert "ucnamespace" not in calls[0]


@pytest.mark.parametrize(
    "limit,token",
    [
        (0, {}),
        (251, {}),
        (True, {}),
        ("250", {}),
        (250, None),
        (250, {"action": "edit"}),
        (250, {"uccontinue": None}),
    ],
)
def test_gateway_rejects_invalid_request_before_site_access(monkeypatch, limit, token):
    wiki = Wiki()
    monkeypatch.setattr(wiki, "site", lambda *_: pytest.fail("Invalid request reached site"))
    with pytest.raises(GuardError):
        wiki.bot_contributions(limit, token)


def test_cli_writes_evidence_summary_and_refuses_overwrite_before_read(
    tmp_path, monkeypatch, capsys
):
    calls = []

    class Stub:
        def bot_contributions(self, limit, token):
            calls.append((limit, token))
            return response([contribution()])

    monkeypatch.setattr(cli, "Wiki", Stub)
    output = tmp_path / "runs/review/candidates.json"
    arguments = ["publication-candidates", "--output", str(output), "--summary"]
    assert cli.main(arguments) == 0
    summary = json.loads(capsys.readouterr().out)
    raw = output.read_bytes()
    assert summary["artifact"]["sha256"] == digest(raw)
    assert summary["signals"]["candidate_count"] == 1
    assert summary["signals"]["mainspace_publication_allowed"] is False
    assert "responses" not in summary
    assert json.loads(raw)["candidates"][0]["status"] == "review_required"
    assert cli.main(arguments) == 1
    assert "Output exists" in capsys.readouterr().err
    assert len(calls) == 1
    assert output.read_bytes() == raw


@pytest.mark.parametrize("paired", [False, True])
def test_configured_broker_discovery_fails_closed(monkeypatch, capsys, tmp_path, paired):
    monkeypatch.setenv("MGWIKI_BROKER_SOCKET", "/broker/socket")
    monkeypatch.delenv("MGWIKI_CAPABILITY_FILE", raising=False)
    if paired:
        monkeypatch.setenv("MGWIKI_CAPABILITY_FILE", "/broker/cap")
    monkeypatch.setattr(cli, "Wiki", lambda: pytest.fail("Configured broker bypassed"))
    output = tmp_path / "candidates.json"
    assert cli.main(["publication-candidates", "--output", str(output)]) == 1
    assert "no fallback" in capsys.readouterr().err
    assert not output.exists()


def test_agent_command_and_review_contract_retain_authority_limits():
    agent = (ROOT / ".opencode/agents/mgwiki-publisher.md").read_text()
    command = (ROOT / ".opencode/commands/mgpublish.md").read_text()
    contract = (ROOT / "docs/publication-review.md").read_text()
    assert "mode: primary" in agent
    assert "resource: mgwiki-article\n    effect: allow" in agent
    assert "review-only/no-save" in agent
    assert "no remote writes" in agent
    assert "publication_blocked_policy" in agent
    assert "article bodies" in agent
    assert "agent: mgwiki-publisher" in command
    assert "$ARGUMENTS" in command
    assert "Mainspace promotion is NOT implemented" in contract
    assert "quality_ready requires every gate passed" in contract
    assert "final live snapshots" in contract
    assert "contradictions alone nonblocking" in contract
