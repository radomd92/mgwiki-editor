"""Reusable local section planning, assembly and coverage; no editorial attestations."""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

import mwparserfromhell as mw

from .archives import clean_citation_archives
from .artifacts import evidence_path, read_text, write_new
from .core import GuardError, digest, json_bytes, read_json
from .links import adapt_links, load_link_map
from .memos import vocabulary_records
from .packets import MARKER_PREFIX, protect_citations, restore_markers
from .readers import lossless_reader
from .units import compact_reader, reconstruct, unit_plan
from .wikitext import (
    convert_citations,
    convert_related_hatnotes,
    inventory,
    promote_article_categories,
    reference_inventory,
)


def _editable_job(job: Path) -> None:
    """Local workflow never amends prepared jobs or uncertain save attempts."""
    for name in ("proposal.json", "receipt.json"):
        path = job / name
        if path.exists() or path.is_symlink():
            raise GuardError("Prepared/save-attempt job: use a fresh job, not local reassembly.")


def heading_ranges(
    source: str, level: int = 2, *, include_levels: bool = False
) -> list[dict[str, Any]]:
    """Split at top-level parsed headings; keep lead, appendices and every source byte."""
    if not 1 <= level <= 6:
        raise GuardError("Heading level must be between 1 and 6.")
    boundaries = [(0, "lead", 0)]
    offset = 0
    for node in mw.parse(source).nodes:
        if isinstance(node, mw.nodes.Heading) and node.level <= level:
            if offset == 0:
                boundaries[0] = (0, str(node.title).strip(), node.level)
            else:
                boundaries.append((offset, str(node.title).strip(), node.level))
        offset += len(str(node))
    ranges = []
    for index, (start, heading, heading_level) in enumerate(boundaries):
        end = boundaries[index + 1][0] if index + 1 < len(boundaries) else len(source)
        # Heading boundaries occur at line starts; an empty source is rejected by caller.
        slug = re.sub(r"[^\w-]+", "-", heading.casefold()).strip("-")[:60] or "section"
        ranges.append(
            {
                "id": f"{index:02d}-{slug}",
                "heading": heading,
                **({"level": heading_level} if include_levels else {}),
                "start": source[:start].count("\n") + 1,
                "end": source[:end].count("\n") + int(end > 0 and source[end - 1] != "\n"),
            }
        )
    return ranges


def budget_outline(source: str) -> list[dict[str, Any]]:
    """Rank heading introductions by depth, keeping source order within each level."""
    rows = heading_ranges(source, 6, include_levels=True)
    parents = []
    for row in rows:
        while parents and parents[-1]["level"] >= row["level"]:
            parents.pop()
        row["parent"] = parents[-1]["id"] if parents else None
        if row["level"]:
            parents.append(row)
    return sorted(rows, key=lambda row: row["level"])


AUTO_GROUP_BYTES = 16_000
AUTO_GROUP_HEADINGS = 4


def group_ranges(
    source: str, ranges: list[dict[str, Any]], max_bytes: int, *, automatic: bool = False
) -> list[dict[str, Any]]:
    """Merge adjacent short sections into one worker assignment; keep every source byte.

    Fewer, coherent assignments reduce repeated fixed policy context per article.
    The first section's safe ID names the group; merged headings stay in the source
    fragment, so no heading, byte, or line range is dropped or reordered.
    """
    if type(max_bytes) is not int or not 0 <= max_bytes <= 50_000:
        raise GuardError("Group size must be an integer between 0 and 50000 bytes.")
    if max_bytes == 0:
        return ranges
    lines = source.splitlines(keepends=True)
    sizes = [len("".join(lines[row["start"] - 1 : row["end"]]).encode("utf-8")) for row in ranges]
    groups: list[dict[str, Any]] = []
    for row, size in zip(ranges, sizes, strict=True):
        previous = groups[-1] if groups else None
        # Keep the lead (or first headed section) independent. Never automatically
        # turn a multi-section article into a single worker assignment.
        if automatic and previous is not None:
            if len(groups) == 1 or len(previous["merged_ids"]) >= AUTO_GROUP_HEADINGS:
                previous = None
        if previous is not None and previous["group_bytes"] + size <= max_bytes:
            previous["end"] = row["end"]
            previous["group_bytes"] += size
            previous["headings"].append(row["heading"])
            previous["merged_ids"].append(row["id"])
            continue
        groups.append(
            {**row, "group_bytes": size, "headings": [row["heading"]], "merged_ids": [row["id"]]}
        )
    return groups


def _ranges(source: str, ranges: Any) -> list[dict[str, Any]]:
    """Require ordered, complete, disjoint coverage; omissions need separate editorial work."""
    if not isinstance(ranges, list) or not ranges:
        raise GuardError("Section ranges must be a nonempty JSON list.")
    count = len(source.splitlines(keepends=True))
    cursor = 1
    seen = set()
    for row in ranges:
        if not isinstance(row, dict):
            raise GuardError("Invalid section range.")
        ident, start, end = (row.get(key) for key in ("id", "start", "end"))
        if (
            not isinstance(ident, str)
            or not re.fullmatch(r"[\w-]+", ident)
            or ident in seen
            or type(start) is not int
            or type(end) is not int
            or start != cursor
            or not start <= end <= count
        ):
            raise GuardError("Sections need unique safe IDs and contiguous inclusive line ranges.")
        seen.add(ident)
        cursor = end + 1
    if cursor != count + 1:
        raise GuardError("Section ranges must cover the complete source, including appendices.")
    return ranges


def plan_sections(
    job: Path,
    *,
    ranges: Path | None = None,
    level: int = 2,
    group_max_bytes: int | None = 0,
    mask_citations: bool = False,
    units: bool = False,
) -> dict[str, Any]:
    """Create exclusive worker inputs and portable plan; leave all existing artifacts alone."""
    job = job.resolve()
    _editable_job(job)
    if units and not mask_citations:
        raise GuardError("Translation units require automatic citation protection.")
    source = read_text(job / "source.wiki")
    if not source.strip():
        raise GuardError("Cannot plan an empty source.")
    if (job / "sections").is_symlink():
        raise GuardError("Section parent must not be a symlink.")
    rows = _ranges(source, read_json(ranges) if ranges else heading_ranges(source, level))
    headings = len(rows)
    # Only the local CLI opts in via None. Explicit ranges are editorial boundaries.
    automatic = group_max_bytes is None and ranges is None
    if group_max_bytes is None:
        group_max_bytes = AUTO_GROUP_BYTES if automatic else 0
    rows = group_ranges(source, rows, group_max_bytes, automatic=automatic)
    lines = source.splitlines(keepends=True)
    plan = []
    outputs = {}
    protected_count = 0
    for row in rows:
        directory = f"sections/{row['id']}"
        if (job / directory).exists() or (job / directory).is_symlink():
            raise GuardError(f"Section directory exists; preserve it: {directory}")
        fragment = "".join(lines[row["start"] - 1 : row["end"]]).encode("utf-8")
        outputs[job / directory / "source.wiki"] = fragment
        reader_name = directory + "/source-reader.jsonl"
        reader = lossless_reader(fragment.decode("utf-8"), pack_lines=True)
        outputs[job / reader_name] = reader
        if mask_citations:
            worker, protected = protect_citations(fragment.decode(), automatic=True)
            if protected:
                worker_path = directory + "/worker-reader.jsonl"
                view = lossless_reader(worker, pack_lines=True)
                outputs[job / worker_path] = view
                row["citation_reader"] = {
                    "path": worker_path,
                    "sha256": digest(view),
                    "count": len(protected),
                }
                protected_count += len(protected)
                if units and (slots := unit_plan(worker, row["id"])):
                    name = directory + "/units.json"
                    data = json_bytes(slots)
                    outputs[job / name] = data
                    view = compact_reader(slots)
                    outputs[job / directory / "units.tsv"] = view
                    row["compact_sha256"] = digest(view)
                    row["unit_reader"] = {
                        "path": name,
                        "sha256": digest(data),
                        "count": len(slots["units"]),
                    }
        plan.append(
            {
                **row,
                "directory": directory,
                "source_sha256": digest(fragment),
                "status": "pending",
                "reader": {"path": reader_name, "sha256": digest(reader), "pack_lines": True},
            }
        )
    pinned = {"source.wiki": digest(source.encode("utf-8"))}
    for name in ("job.json", "existing.wiki", "sandbox.wiki"):
        if (job / name).is_file():
            pinned[name] = digest((job / name).read_bytes())
    outputs[job / "section-plan.json"] = json_bytes(plan)
    inputs = {"schema": 1, "artifacts": pinned}
    if mask_citations:
        inputs["mask_citations"] = True
    if units:
        inputs["units"] = True
        inputs["compact"] = True
    outputs[job / "section-inputs.json"] = json_bytes(inputs)
    outputs[job / "source-inventory.json"] = json_bytes(inventory(source))
    write_new(outputs)
    return {
        "job": str(job),
        "sections": len(plan),
        "source_sections": headings,
        "protected_citations": protected_count,
        **({"unit_sections": [r["id"] for r in plan if "unit_reader" in r]} if units else {}),
        "group_max_bytes": group_max_bytes,
        "status": "planned",
        "editorial_review": "pending",
        "source_sha256": pinned["source.wiki"],
    }


def _load_plan(
    job: Path, *, packets: dict[str, tuple[str, list[dict[str, str]]]] | None = None
) -> list[dict[str, Any]]:
    inputs = read_json(job / "section-inputs.json")
    if (
        not isinstance(inputs, dict)
        or inputs.get("schema") != 1
        or type(inputs.get("mask_citations", False)) is not bool
        or type(inputs.get("units", False)) is not bool
        or (inputs.get("units") and not inputs.get("mask_citations"))
        or not isinstance(inputs.get("artifacts"), dict)
        or "source.wiki" not in inputs["artifacts"]
    ):
        raise GuardError("Invalid section input manifest; create a fresh plan.")
    for name, expected in inputs["artifacts"].items():
        if digest(evidence_path(job, name).read_bytes()) != expected:
            raise GuardError(f"Pinned section input changed: {name}")
    plan = _ranges(read_text(job / "source.wiki"), read_json(job / "section-plan.json"))
    lines = read_text(job / "source.wiki").splitlines(keepends=True)
    for row in plan:
        if row.get("directory") != f"sections/{row['id']}":
            raise GuardError("Section directory must match its job-relative ID.")
        raw = evidence_path(job, row["directory"] + "/source.wiki").read_bytes()
        expected = "".join(lines[row["start"] - 1 : row["end"]]).encode("utf-8")
        if raw != expected or digest(raw) != row.get("source_sha256"):
            raise GuardError(f"Section source changed: {row['id']}")
        # Legacy plans have no reader. New views must match their exact source,
        # not just an editable hash or a worker's claim of having read a summary.
        if "reader" in row:
            reader = row["reader"]
            if not isinstance(reader, dict) or reader.get("path") != (
                row["directory"] + "/source-reader.jsonl"
            ):
                raise GuardError(f"Invalid section reader: {row['id']}")
            view = evidence_path(job, reader["path"]).read_bytes()
            packed = reader.get("pack_lines", False)
            if type(packed) is not bool:
                raise GuardError(f"Invalid section reader: {row['id']}")
            expected_view = lossless_reader(raw.decode("utf-8"), pack_lines=packed)
            if view != expected_view or digest(view) != reader.get("sha256"):
                raise GuardError(f"Section reader changed: {row['id']}")
        if not inputs.get("mask_citations"):
            if "citation_reader" in row:
                raise GuardError("Unexpected citation reader.")
        else:
            worker, protected = protect_citations(raw.decode(), automatic=True)
            if protected:
                path = row["directory"] + "/worker-reader.jsonl"
                view = lossless_reader(worker, pack_lines=True)
                if (
                    row.get("citation_reader")
                    != {
                        "path": path,
                        "sha256": digest(view),
                        "count": len(protected),
                    }
                    or evidence_path(job, path).read_bytes() != view
                ):
                    raise GuardError(f"Citation reader changed: {row['id']}")
                if packets is not None:
                    packets[row["id"]] = (worker, protected)
            elif "citation_reader" in row:
                raise GuardError("Unexpected citation reader.")
        if inputs.get("compact") and "unit_reader" in row:
            view = evidence_path(job, row["directory"] + "/units.tsv").read_bytes()
            if digest(view) != row.get("compact_sha256"):
                raise GuardError("Compact reader changed.")
        elif "compact_sha256" in row:
            raise GuardError("Unexpected compact reader.")
        if inputs.get("units") and "citation_reader" in row:
            slots = unit_plan(worker, row["id"])
            if slots:
                name = row["directory"] + "/units.json"
                data = json_bytes(slots)
                if (
                    row.get("unit_reader")
                    != {"path": name, "sha256": digest(data), "count": len(slots["units"])}
                    or evidence_path(job, name).read_bytes() != data
                    or (inputs.get("compact") and view != compact_reader(slots))
                ):
                    raise GuardError(f"Translation unit plan changed: {row['id']}")
            elif "unit_reader" in row:
                raise GuardError("Unexpected translation unit plan.")
        elif "unit_reader" in row:
            raise GuardError("Unexpected translation unit plan.")
        if row.get("status") in {"blocked", "failed"}:
            raise GuardError(f"Section incomplete: {row['id']}")
    return plan


def _unit_result(job, row, response, terms=()):
    raw = evidence_path(job, row["unit_reader"]["path"]).read_bytes()
    if digest(raw) != row["unit_reader"]["sha256"]:
        raise GuardError("Translation unit plan changed during assembly.")
    state = read_json(job / "job.json") if (job / "job.json").exists() else {}
    language = state.get("source", {}).get("language", "")
    return reconstruct(json.loads(raw), response, language=language, terms=terms)


def check_units(
    job: Path, section: str | None = None, memory: str | None = None, previous: str | None = None
) -> dict:
    """Recompute progress from durable worker responses, including incomplete sections."""
    job = job.resolve()
    _editable_job(job)
    terms = ()
    if memory:
        index = read_json(evidence_path(job, memory))
        language = read_json(job / "job.json")["source"]["language"]
        if index.get("status") != "advisory_only" or index.get("source_language") != language:
            raise GuardError("Expected a matching advisory knowledge-index report.")
        terms = index["matches"]
    prior = {}
    if previous:
        snapshot = read_json(evidence_path(job, previous))
        if not isinstance(snapshot, dict) or not isinstance(snapshot.get("sections"), list):
            raise GuardError("Expected previous units-check report.")
        for item in snapshot["sections"]:
            if not isinstance(item, dict) or not isinstance(item.get("section"), str):
                raise GuardError("Invalid previous unit section.")
            prior[item["section"]] = item
    sections = []
    for row in _load_plan(job):
        if "unit_reader" not in row or (section is not None and row["id"] != section):
            continue
        name = row["directory"] + "/section.wiki"
        response = read_text(evidence_path(job, name)) if (job / name).exists() else ""
        _, report = _unit_result(job, row, response, terms)
        report["plan_sha256"] = row["unit_reader"]["sha256"]
        old = prior.get(row["id"])
        if previous:
            if (
                not old
                or old.get("plan_sha256") != report["plan_sha256"]
                or not isinstance(old.get("unit_sha256"), dict)
            ):
                raise GuardError("Previous report missing or from a different unit plan.")
            hashes = report["unit_sha256"]
            before = old["unit_sha256"]
            changed = {
                int(k.split("-")[-1])
                for k in hashes.keys() | report["retry"].keys()
                if hashes.get(k) != before.get(k)
            }
            neighbors = {n for i in changed for n in (i - 1, i + 1) if 1 <= n <= report["total"]}
            report["changed"] = sorted(changed)
            report["adjacent"] = sorted(neighbors - changed)
        sections.append(report)
    if section and not sections:
        raise GuardError("No such unit section in the pinned plan.")
    return {
        "sections": sections,
        "retry_count": sum(len(s["retry"]) for s in sections),
        "review_count": sum(len(s["review"]) for s in sections),
        "status": "editorial_review_required",
    }


def _worker_vocabulary(job: Path, directory: Path, ident: str) -> list[dict[str, Any]]:
    records = vocabulary_records(read_json(directory / "vocabulary.json"))
    for record in records:
        files = record.get("evidence_files", [])
        if not isinstance(files, list) or any(not isinstance(name, str) for name in files):
            raise GuardError(f"Invalid vocabulary evidence: {ident}")
        evidence = set()
        for name in files:
            # Worker evidence paths are section-relative, including ../../evidence/...
            path = (directory / name).resolve()
            if Path(name).is_absolute() or not path.is_relative_to(job) or not path.is_file():
                raise GuardError(f"Missing or unsafe worker evidence: {ident}: {name}")
            evidence.add(path.relative_to(job).as_posix())
        evidence.update(
            (directory / name).relative_to(job).as_posix()
            for name in ("source.wiki", "section.wiki", "notes.wiki")
        )
        record["evidence_files"] = sorted(evidence)
        record["section_id"] = ident
    return records


def assemble_sections(
    job: Path,
    *,
    output: Path | None = None,
    native_citations: bool = False,
    link_map: str | None = None,
    clean_archives: bool = False,
) -> dict[str, Any]:
    """Assemble a NEW candidate directory, never replace draft/vocabulary/review/proposal."""
    job = job.resolve()
    output = output or job / "assembly"
    if output.exists() or output.is_symlink():
        raise GuardError("Assembly output exists; choose a new candidate directory.")
    output = output.resolve()
    if not output.is_relative_to(job) or output == job:
        raise GuardError("Assembly output must be a new directory inside the job.")
    _editable_job(job)
    packets = {}
    plan = _load_plan(job, packets=packets)
    pieces, notes, vocabulary, conversions, hatnotes = [], [], [], [], []
    category_conversions = []
    restorations = []
    unit_reports, archive_changes = [], []
    artifacts = {
        "section-plan.json": digest((job / "section-plan.json").read_bytes()),
        "section-inputs.json": digest((job / "section-inputs.json").read_bytes()),
    }
    mapping, link_decisions = None, []
    if link_map is not None:
        mapping, link_artifacts = load_link_map(job, link_map)
        artifacts.update(link_artifacts)
    for row in plan:
        directory = job / row["directory"]
        for name in ("section.wiki", "notes.wiki", "vocabulary.json"):
            path = evidence_path(job, row["directory"] + "/" + name)
            artifacts[path.relative_to(job).as_posix()] = digest(path.read_bytes())
        fragment = read_text(directory / "section.wiki")
        handoff = read_text(directory / "notes.wiki")
        if not fragment.strip() or not handoff.strip():
            raise GuardError(f"Empty section or handoff: {row['id']}")
        if "unit_reader" in row:
            reader = row["unit_reader"]
            artifacts[reader["path"]] = reader["sha256"]
            if "compact_sha256" in row:
                artifacts[row["directory"] + "/units.tsv"] = row["compact_sha256"]
            fragment, report = _unit_result(job, row, fragment)
            if fragment is None:
                raise GuardError(
                    f"Run units-check for {row['id']}; repair {list(report['retry'])[:8]}"
                )
            unit_reports.append(report)
        if "citation_reader" in row:
            reader = row["citation_reader"]
            artifacts[reader["path"]] = reader["sha256"]
            worker, records = packets[row["id"]]
            fragment = restore_markers(fragment, records, worker=worker)
            restorations.append(
                {
                    "section_id": row["id"],
                    "restored_sha256": digest(fragment.encode()),
                    "citations": [{"marker": r["marker"], "sha256": r["sha256"]} for r in records],
                }
            )
        elif MARKER_PREFIX in fragment:
            raise GuardError(f"Unexpected citation marker: {row['id']}")
        # Map before citation conversion: original citation metadata stays protected.
        if mapping is not None:
            fragment, decisions = adapt_links(fragment, mapping)
            link_decisions.extend({"section_id": row["id"], **item} for item in decisions)
        fragment, converted_hatnotes = convert_related_hatnotes(fragment, mapping)
        hatnotes.extend({"section_id": row["id"], **item} for item in converted_hatnotes)
        fragment, converted_categories = promote_article_categories(fragment)
        category_conversions.extend(
            {"section_id": row["id"], **item} for item in converted_categories
        )
        if clean_archives:
            fragment, changes = clean_citation_archives(fragment)
            archive_changes.extend({"section_id": row["id"], **item} for item in changes)
        if native_citations:
            fragment, converted = convert_citations(fragment)
            conversions.extend({"section_id": row["id"], **item} for item in converted)
        pieces.append(fragment)
        # Preserve worker notes verbatim; only generated headings use Markdown.
        heading = f"## {row['id']}"
        if "unit_reader" in row:
            heading += (
                f"\n\nSource lines {row['start']}–{row['end']}; "
                f"{report['total']} structurally accepted; "
                f"{len(report['review'])} flagged. See unit-review.json. Review pending."
            )
        notes.append(f"{heading}\n\n{handoff}")
        vocabulary.extend(_worker_vocabulary(job, directory, row["id"]))
        row["status"] = "assembled_pending_coordinator_review"
    draft = pieces[0]
    for fragment in pieces[1:]:
        # Insert separators without stripping significant preformatted indentation,
        # trailing spaces, or newlines from any accepted worker fragment.
        if not draft.endswith("\n"):
            draft += "\n"
        if not draft.endswith("\n\n"):
            draft += "\n"
        draft += fragment
    if not draft.endswith("\n"):
        draft += "\n"
    references = reference_inventory(draft)
    if references["undefined"] or references["conflicts"]:
        raise GuardError("Unresolved/conflicting named references; reconcile worker sections.")
    for record in vocabulary:
        for name in record["evidence_files"]:
            artifacts[name] = digest(evidence_path(job, name).read_bytes())
    outputs = {
        output / "draft.wiki": draft.encode("utf-8"),
        output / "section-handoffs.md": ("\n\n".join(notes) + "\n").encode("utf-8"),
        output / "worker-vocabulary.json": json_bytes(vocabulary),
        output / "integrated-section-plan.json": json_bytes(plan),
        output / "citation-conversions.json": json_bytes(conversions),
        output / "related-hatnote-conversions.json": json_bytes(hatnotes),
        output / "category-conversions.json": json_bytes(category_conversions),
        output / "link-decisions.json": json_bytes(link_decisions),
        output / "inventory.json": json_bytes(inventory(draft)),
        output / "assembly.json": json_bytes(
            {
                "schema": 1,
                "status": "candidate_only",
                "editorial_review": "pending",
                "draft_sha256": digest(draft.encode("utf-8")),
                "inputs": artifacts,
                "evidence_path_base": "job",
                "native_citations": native_citations,
                "citation_restorations": restorations,
                "link_map": link_map,
            }
        ),
    }
    if unit_reports:
        outputs[output / "unit-review.json"] = json_bytes(unit_reports)
    if clean_archives:
        outputs[output / "archive-changes.json"] = json_bytes(archive_changes)
    write_new(outputs)
    return {
        "output": str(output),
        "sections": len(plan),
        "vocabulary_entries": len(vocabulary),
        "restored_citations": sum(len(r["citations"]) for r in restorations),
        "status": "candidate_only",
        "editorial_review": "pending",
    }


def coverage_report(job: Path, draft: Path) -> dict[str, Any]:
    """Report differences only; source disagreements and omissions remain editorial decisions."""
    source_bytes = (job / "source.wiki").read_bytes()
    draft_bytes = draft.read_bytes()
    source = inventory(source_bytes.decode("utf-8"))
    candidate = inventory(draft_bytes.decode("utf-8"))
    expected, actual = Counter(source["files"]), Counter(candidate["files"])
    source_refs = source["references"]
    draft_refs = candidate["references"]
    source_named = {(row["group"], row["name"]): row["calls"] for row in source_refs["named"]}
    draft_named = {(row["group"], row["name"]): row["calls"] for row in draft_refs["named"]}
    return {
        "schema": 1,
        "status": "review_required",
        "source_sha256": digest(source_bytes),
        "draft_sha256": digest(draft_bytes),
        "missing_files": dict(expected - actual),
        "extra_files": dict(actual - expected),
        "missing_source_urls": sorted(set(source["urls"]) - set(candidate["urls"])),
        "missing_reference_names": [
            {"group": group, "name": name}
            for group, name in sorted(source_named.keys() - draft_named.keys())
        ],
        "extra_reference_names": [
            {"group": group, "name": name}
            for group, name in sorted(draft_named.keys() - source_named.keys())
        ],
        "source_named_reference_calls": sum(source_named.values()),
        "draft_named_reference_calls": sum(draft_named.values()),
        "source_anonymous_references": source_refs["anonymous_count"],
        "draft_anonymous_references": draft_refs["anonymous_count"],
        "draft_reference_definition_conflicts": draft_refs["conflicts"],
        "source": source,
        "draft": candidate,
        "limits": "Raw-markup comparison only. Template filenames are candidates; transclusions "
        "not expanded. Reference comparison is by exact group/name, not citation content. "
        "No Commons/license verification, semantic link matching, "
        "translation review, omission authorization, or publication approval.",
    }
