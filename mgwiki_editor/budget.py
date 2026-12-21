"""Incremental, revision-pinned source reads and deterministic budget reports."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import mwparserfromhell as mw

from .artifacts import evidence_path, read_text, write_new
from .core import (
    GuardError,
    Wiki,
    character_budget,
    check_state,
    digest,
    job_path,
    json_bytes,
    read_json,
)
from .references import reference_nodes
from .usage import session_usage
from .wikitext import inventory
from .workflow import _editable_job, budget_outline


def _inputs(job: Path):
    state = read_json(evidence_path(job, "job.json"))
    check_state(state)
    draft = read_text(evidence_path(job, "draft.wiki"))
    return state, draft, character_budget(state, draft)


def _outline(source: dict, sections: list) -> list[dict]:
    """Keep local numeric section IDs, excluding headings transcluded from other pages."""
    rows = []
    parents = []
    for section in sections:
        index = str(section["index"])
        origin = section.get("fromtitle") or source["title"]
        if not index.isdecimal() or origin.replace("_", " ") != source["title"]:
            continue
        level = int(section["level"])
        if not 1 <= level <= 6 or int(index) <= 0:
            raise GuardError("Unexpected source outline.")
        while parents and parents[-1]["level"] >= level:
            parents.pop()
        row = {
            "index": int(index),
            "level": level,
            "heading": section["line"],
            "parent": parents[-1]["index"] if parents else None,
        }
        rows.append(row)
        parents.append(row)
    return sorted(rows, key=lambda row: row["level"])


def source_section(wiki: Wiki, job: Path, index: int | None, dependency: bool) -> dict:
    """Fetch one needed source section or outline. Never rewrite a pinned snapshot."""
    job = job_path(job)
    _editable_job(job)
    state, _, report = _inputs(job)
    source = state["source"]
    if source.get("scope") != "lead":
        raise GuardError("Use budget-check --outline for a legacy full-source job.")
    if index is not None and index <= 0:
        raise GuardError("Use pinned source.wiki for the lead; body indices start at 1.")
    name = "budget-outline.json" if index is None else f"budget-section-{index}.wiki"
    path = job / name
    result = {"path": str(path), "source_revision": source["revision_id"]}
    if not path.exists():
        if report["stop_expansion"] and not dependency:
            raise GuardError("Stop expansion; target or hard limit reached.")
        if index is not None:
            outline = read_json(evidence_path(job, "budget-outline.json"))
            if not any(row["index"] == index for row in outline):
                raise GuardError("Choose an index in the pinned source outline.")
        part = wiki.source_part(source, index)
        raw = json_bytes(_outline(source, part)) if index is None else part.encode()
        write_new({path: raw})
    raw = evidence_path(job, name).read_bytes()
    result["sha256"] = digest(raw)
    if index is None:
        result["outline"] = read_json(path)
    else:
        # MediaWiki section responses can include children. Expose just their ranges.
        result["ranges"] = budget_outline(raw.decode())
    return result


def _parts(text: str) -> dict[tuple[str, int], str]:
    """Identify introductions independently of section numbering and moved siblings."""
    counts = Counter()
    parts = {}
    lines = text.splitlines(keepends=True)
    for row in budget_outline(text):
        heading = row["heading"]
        counts[heading] += 1
        parts[heading, counts[heading]] = "".join(lines[row["start"] - 1 : row["end"]])
    return parts


def _markers(text: str) -> tuple[Counter, Counter]:
    links = Counter((link["target"], link["label"]) for link in inventory(text)["links"])
    refs = Counter(node["raw"] for node in reference_nodes(text)[0] if node["kind"] == "ref")
    return links, refs


def change_report(before: str, after: str) -> dict:
    """Restrict detailed inventories to changed introductions, including deletions."""
    old, new = _parts(before), _parts(after)
    removed = [v for k, v in old.items() if new.get(k) != v]
    added = [v for k, v in new.items() if old.get(k) != v]
    old_links, old_refs = _markers("\n".join(removed))
    links, refs = _markers("\n".join(added))
    prior = Counter(line.strip() for line in before.splitlines() if line.strip())
    current = Counter(line.strip() for line in after.splitlines() if line.strip())
    return {
        "changed_sections": [k[0] for k, v in new.items() if old.get(k) != v],
        "removed_sections": [k[0] for k in old if k not in new],
        "added_links": list((links - old_links).elements()),
        "removed_links": list((old_links - links).elements()),
        "added_references": list((refs - old_refs).elements()),
        "removed_references": list((old_refs - refs).elements()),
        "duplicate_line_candidates": [
            line
            for line, count in current.items()
            if count > max(1, prior[line]) and len(line) > 20
        ],
    }


def empty_headings(text: str) -> Counter:
    """Find headings without content in their entire subtree."""
    empty = Counter()
    pending = []
    for node in mw.parse(text).nodes:
        if isinstance(node, mw.nodes.Heading):
            while pending and pending[-1].level >= node.level:
                empty[str(pending.pop().title).strip()] += 1
            pending.append(node)
        elif not isinstance(node, mw.nodes.Comment) and str(node).strip():
            pending.clear()
    empty.update(str(node.title).strip() for node in pending)
    return empty


def execution_report(
    job: Path, *, outline=False, changes=False, usage=None, no_change=False
) -> dict:
    """Report measured changes and reviewed coverage without contacting Wikimedia."""
    job = job_path(job)
    state, draft, report = _inputs(job)
    review = read_json(evidence_path(job, "review.json"))
    base = state["sandbox"] if state["sandbox"]["revision_id"] else state["existing"]
    if no_change:
        if (job / "receipt.json").exists():
            raise GuardError("Cannot declare no change after a save attempt.")
        base = state["existing"]
        draft = base["text"]
        report = character_budget(state, draft)
    counters = session_usage(read_json(usage)) if usage else None
    report.update(
        destination=state["destination"],
        size_basis="original" if no_change else "draft",
        translated_sections=[] if no_change else review.get("translated_sections", []),
        lead_status="unchanged" if no_change else review.get("lead_status", "pending"),
        quality_conflicts=review.get("quality_conflicts", []),
        token_consumption=counters["totals"] if counters and counters["sessions"] else None,
    )
    if outline:
        report["outline"] = budget_outline(state["source"]["text"])
        if (job / "budget-outline.json").exists():
            report["outline"].extend(read_json(evidence_path(job, "budget-outline.json")))
        report["draft_outline"] = budget_outline(draft)
    if changes:
        report["changes"] = change_report(base["text"], draft)
        report["new_empty_headings"] = list(empty_headings(draft) - empty_headings(base["text"]))
    return report
