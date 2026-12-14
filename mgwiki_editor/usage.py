"""Offline OpenCode session-counter snapshots; no server or provider calls."""

from __future__ import annotations

import math
from typing import Any

from .core import GuardError


def session_usage(
    data: Any,
    *,
    sessions: list[str] | None = None,
    words: int | None = None,
    published: int | None = None,
) -> dict[str, Any]:
    """Sum unique root sessions or explicit IDs; never silently mix parents/children."""
    if isinstance(data, dict):
        data = data.get("data")
    if not isinstance(data, list):
        raise GuardError("Usage input must be a session list or API data-list response.")
    selected = set(sessions or [])
    seen, rows = {}, []
    for row in data:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str):
            raise GuardError("Usage sessions need exact IDs.")
        if row.get("parentID") is not None and not isinstance(row["parentID"], str):
            raise GuardError("Usage parentID must be a session ID or null.")
        ident = row["id"]
        if ident in seen:
            if row != seen[ident]:
                raise GuardError("Conflicting usage snapshots for the same session.")
            continue
        seen[ident] = row
        if (selected and ident not in selected) or (not selected and row.get("parentID")):
            continue
        tokens = row.get("tokens")
        if not isinstance(tokens, dict) or not isinstance(tokens.get("cache"), dict):
            raise GuardError("Usage snapshot lacks token/cache counters.")
        counters = {key: tokens.get(key) for key in ("input", "output", "reasoning")}
        counters.update(
            cache_read=tokens["cache"].get("read"), cache_write=tokens["cache"].get("write")
        )
        if any(type(value) is not int or value < 0 for value in counters.values()):
            raise GuardError("Usage counters must be nonnegative integers.")
        detail = {
            k: row[k] for k in ("agent", "model", "article", "phase") if isinstance(row.get(k), str)
        }
        if row.get("cost") is not None:
            cost = row["cost"]
            if type(cost) not in (int, float) or not math.isfinite(cost) or cost < 0:
                raise GuardError("Invalid reported session cost.")
            detail["cost"] = cost
        rows.append({"id": ident, "parentID": row.get("parentID"), **detail, **counters})
    if selected - {row["id"] for row in rows}:
        raise GuardError("Requested session missing from usage snapshot.")
    included = {row["id"] for row in rows}
    for row in rows:
        ancestors = {row["id"]}
        parent = row["parentID"]
        while parent is not None:
            if parent in ancestors:
                raise GuardError("Cyclic usage session ancestry.")
            if parent in included:
                raise GuardError("Do not aggregate ancestor/child usage; semantics unverified.")
            ancestors.add(parent)
            parent = seen.get(parent, {}).get("parentID")
    keys = ("input", "output", "reasoning", "cache_read", "cache_write")
    totals = {key: sum(row[key] for row in rows) for key in keys}
    denominator = totals["input"] + totals["output"] + totals["cache_read"]
    metrics = {}
    if rows and all("cost" in r for r in rows):
        metrics["reported_cost"] = sum(r["cost"] for r in rows)
        if all("phase" in r for r in rows):
            metrics["retry_session_cost"] = sum(r["cost"] for r in rows if r["phase"] == "retry")
    for label, count, factor in [
        ("translated_words", words, 1000),
        ("published_articles", published, 1),
    ]:
        if count is None:
            continue
        if type(count) is not int or count < 0:
            raise GuardError("Usage denominators must be nonnegative integers.")
        metrics[label] = count
        if count:
            key = "per_1000_words" if factor == 1000 else "per_published_article"
            metrics[key] = {k: v * factor / count for k, v in totals.items()}
            if "reported_cost" in metrics:
                metrics[key]["reported_cost"] = metrics["reported_cost"] * factor / count
    return {
        "schema": 1,
        "view": "session_counter_snapshot",
        "sessions": rows,
        "totals": totals,
        **({"metrics": metrics} if metrics else {}),
        "cache_read_fraction": totals["cache_read"] / denominator if denominator else None,
        "limits": "Only supplied snapshots/selected sessions; not complete project usage or an "
        "invoice. Reasoning separate, not added to output. Parent/child aggregation "
        "semantics unverified. No provider cost inferred. Compare same scope/model "
        "before/after; never skip editorial/save guards to meet a token budget.",
    }
