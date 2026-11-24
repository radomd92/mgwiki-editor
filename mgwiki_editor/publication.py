"""Read-only draft discovery; contribution membership never proves publication quality."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from .core import ACCOUNT, PREFIX, GuardError, Wiki, digest, json_bytes, now, sandbox_title

CONTRIBUTION_LIMIT = 250


def publication_candidates(wiki: Wiki) -> dict[str, Any]:
    """Inspect at most the latest 250 edits, then deduplicate exact sandbox titles.

    Do not filter namespaces remotely: that would inspect 250 sandbox edits rather
    than the requested 250 account contributions. Preserve all response pages as
    evidence. Never fetch candidate bodies, follow redirects or mutate review gates.
    """
    responses, rows = [], []
    continuation: dict[str, str] = {}
    seen_tokens: set[tuple[tuple[str, str], ...]] = set()
    seen_revisions: set[int] = set()
    previous_timestamp = None
    while len(rows) < CONTRIBUTION_LIMIT:
        remaining = CONTRIBUTION_LIMIT - len(rows)
        response = wiki.bot_contributions(remaining, continuation)
        if not isinstance(response, dict) or any(
            key in response for key in ("error", "errors", "warnings")
        ):
            raise GuardError("Failed or warning-bearing contribution response; queue incomplete.")
        query = response.get("query")
        page = query.get("usercontribs") if isinstance(query, dict) else None
        if not isinstance(page, list) or len(page) > remaining:
            raise GuardError("Invalid or oversized contribution page; queue incomplete.")
        for row in page:
            if (
                not isinstance(row, dict)
                or type(row.get("revid")) is not int
                or row["revid"] <= 0
                or row["revid"] in seen_revisions
                or not isinstance(row.get("timestamp"), str)
                or not row["timestamp"].endswith("Z")
            ):
                raise GuardError("Invalid or repeated contribution revision; queue incomplete.")
            try:
                timestamp = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
            except ValueError as exc:
                raise GuardError("Invalid contribution timestamp; queue incomplete.") from exc
            if previous_timestamp is not None and timestamp > previous_timestamp:
                raise GuardError("Contributions are not newest-first; queue incomplete.")
            previous_timestamp = timestamp
            seen_revisions.add(row["revid"])
        rows.extend(page)
        responses.append(response)
        if "continue" not in response:
            break
        continuation = response["continue"]
        if (
            not isinstance(continuation, dict)
            or set(continuation) != {"continue", "uccontinue"}
            or any(not isinstance(value, str) or not value for value in continuation.values())
            or not page
        ):
            raise GuardError("Invalid or non-progressing contribution continuation.")
        token = tuple(sorted(continuation.items()))
        if token in seen_tokens:
            raise GuardError("Repeated contribution continuation; queue incomplete.")
        seen_tokens.add(token)

    candidates: dict[str, dict[str, Any]] = {}
    excluded = []
    for row in rows:
        page_title = row.get("title")
        reason = None
        if any(key in row for key in ("titlehidden", "suppressed")):
            reason = "hidden_contribution"
        elif type(row.get("ns")) is not int or not isinstance(page_title, str):
            raise GuardError("Contribution title/namespace missing; queue incomplete.")
        elif row["ns"] != 2 or not page_title.startswith(PREFIX):
            reason = "outside_sandbox_scope"
        else:
            try:
                if sandbox_title(page_title[len(PREFIX) :]) != page_title:
                    reason = "noncanonical_sandbox_title"
            except GuardError:
                reason = "invalid_sandbox_title"
        if reason:
            excluded.append({"revision_id": row["revid"], "reason": reason})
            continue
        if page_title in candidates:
            candidates[page_title]["contribution_count"] += 1
            continue
        candidates[page_title] = {
            "sandbox_title": page_title,
            "article_title_hint": page_title[len(PREFIX) :],
            "latest_bot_revision_id": row["revid"],
            "latest_bot_timestamp": row["timestamp"],
            "contribution_count": 1,
            "status": "review_required",
        }
    return {
        "schema": 1,
        "kind": "publication_candidates",
        "status": "review_required",
        "account": ACCOUNT,
        "language": "mg",
        "captured_at": now(),
        "contribution_limit": CONTRIBUTION_LIMIT,
        "contributions_scanned": len(rows),
        "older_contributions_available": "continue" in responses[-1],
        "candidate_count": len(candidates),
        "candidates": list(candidates.values()),
        "excluded": excluded,
        "response_sha256": digest(json_bytes(responses)),
        "responses": responses,
        "mainspace_publication_allowed": False,
        "limits": "Discovery only; not quality review, current page revisions or save authority. "
        "Mainspace publication and page moves remain forbidden by project policy.",
    }
