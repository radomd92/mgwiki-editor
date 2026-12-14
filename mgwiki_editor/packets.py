"""Offline worker packets: protect bibliography bytes, never infer translation quality."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Any

import mwparserfromhell as mw

from .artifacts import evidence_path, read_evidence, read_text, write_new
from .core import GuardError, digest, json_bytes
from .readers import lossless_reader

MARKER_PREFIX = "⟦MGWIKI-CITE-"
MARKER_RE = re.compile(r"⟦MGWIKI-CITE-[0-9a-f]{16}-[0-9]+⟧")
LITERAL_TAGS = {"nowiki", "pre", "code", "syntaxhighlight", "source", "math", "chem"}
CITATIONS = {
    "cite web",
    "cite book",
    "cite journal",
    "cite news",
    "cite encyclopedia",
    "cite conference",
    "cite report",
    "cite press release",
    "citation",
    "lien web",
    "ouvrage",
}
IDENTIFIERS = {"title", "titre", "url", "doi", "isbn", "journal", "publisher", "éditeur"}
PROSE_FIELDS = {
    "quote",
    "quotation",
    "citation",
    "extrait",
    "passage",
    "trans-quote",
    "text",
    "texte",
    "note",
    "notes",
    "annotation",
    "commentaire",
    "postscript",
}


def _new_output(job: Path, output: Path) -> Path:
    """Constrain candidate directories; never write through symlink parents."""
    job = job.resolve()
    if output.is_symlink():
        raise GuardError("Packet output must not be a symlink.")
    resolved = output.resolve()
    if resolved == job or not resolved.is_relative_to(job):
        raise GuardError("Packet output must be a new directory inside the job.")
    # Check the lexical path too: an internal symlink is not a fresh output parent.
    for parent in (output, *output.parents):
        if parent.is_symlink():
            raise GuardError("Packet output must not use symlink parents.")
    if resolved.exists():
        raise GuardError("Packet output exists; preserve it.")
    return resolved


def protect_citations(text: str, *, automatic: bool = False) -> tuple[str, list[dict[str, str]]]:
    """Mask only identifiable bibliography templates, not prose notes or quotes.

    Deliberately leave references' outer tags, name/group, notes, IPA, filenames,
    quotations and unrecognized markup visible. French `citation` with positional
    quotation text is NOT a bibliography template. Never expand remote templates.
    """
    if MARKER_PREFIX in text:
        raise GuardError("Source contains reserved citation-marker text.")
    code = mw.parse(text)
    if str(code) != text:
        raise GuardError("Parser did not preserve source bytes.")
    records: list[dict[str, str]] = []
    namespace = digest(text.encode("utf-8"))[:16]

    def walk(part, depth: int = 0) -> None:
        if depth > 80:
            raise GuardError("Citation nesting exceeds the inspection limit.")
        for node in list(part.nodes):
            if isinstance(node, mw.nodes.Tag) and str(node.tag).strip().casefold() in LITERAL_TAGS:
                continue
            if isinstance(node, mw.nodes.Template):
                name = re.sub(r"[_\s]+", " ", str(node.name).strip()).casefold()
                identifiable = any(
                    str(param.name).strip().casefold() in IDENTIFIERS and str(param.value).strip()
                    for param in node.params
                )
                has_prose = any(
                    str(param.name).strip().casefold() in PROSE_FIELDS
                    or (name == "citation" and str(param.name).strip().isdecimal())
                    for param in node.params
                )
                if (
                    automatic
                    and name in CITATIONS
                    and (
                        has_prose
                        or any(
                            not param.showkey
                            or str(param.name).strip().isdecimal()
                            or re.search(
                                r"quote|quotation|passage|note|extrait|comment|annotation",
                                str(param.name),
                                re.I,
                            )
                            for param in node.params
                        )
                    )
                ):
                    continue
                if name in CITATIONS and identifiable and not has_prose:
                    raw = str(node)
                    marker = f"{MARKER_PREFIX}{namespace}-{len(records) + 1}⟧"
                    if automatic and (len(raw) <= len(marker) or re.search(r"<ref\b", raw, re.I)):
                        continue
                    records.append({"marker": marker, "raw": raw, "sha256": digest(raw.encode())})
                    part.replace(node, marker, recursive=False)
                    continue
            for child in node.__children__():
                walk(child, depth + 1)

    walk(code)
    return str(code), records


def _marker_refs(text: str) -> dict[str, tuple[str, str]]:
    """Keep citations in their original reference name/group; reject hidden markers."""
    refs = {}
    code = mw.parse(text)
    for comment in code.filter_comments():
        if MARKER_PREFIX in str(comment):
            raise GuardError("Citation marker inside comment.")
    for tag in code.filter_tags():
        name = str(tag.tag).strip().casefold()
        if name in LITERAL_TAGS and MARKER_PREFIX in str(tag):
            raise GuardError("Citation marker inside literal markup.")
        if name == "ref":
            attrs = {str(a.name).strip().casefold(): str(a.value) for a in tag.attributes}
            for marker in MARKER_RE.findall(str(tag.contents)):
                refs[marker] = (attrs.get("name", ""), attrs.get("group", ""))
    return refs


def restore_markers(
    text: str, protected: list[dict[str, str]], *, worker: str | None = None
) -> str:
    """Restore only recomputed records; automatic mode also checks order and ref scope."""
    required = [row["marker"] for row in protected]
    actual = MARKER_RE.findall(text)
    if Counter(actual) != Counter(required):
        raise GuardError("Missing, duplicated or unknown citation markers; reconcile section.")
    if MARKER_PREFIX in MARKER_RE.sub("", text):
        raise GuardError("Malformed reserved citation marker.")
    if worker is not None and (actual != required or _marker_refs(worker) != _marker_refs(text)):
        raise GuardError("Citation marker order or reference scope changed; reconcile section.")
    raw = {row["marker"]: row["raw"] for row in protected}
    return MARKER_RE.sub(lambda match: raw[match.group()], text)


def _packet(job: Path, source: str, chunk_chars: int) -> tuple[str, dict[str, Any]]:
    path = evidence_path(job, source)
    text = read_text(path)
    worker, protected = protect_citations(text)
    return worker, {
        "schema": 1,
        "kind": "citation_packet",
        "source": path.relative_to(job).as_posix(),
        "source_sha256": digest(text.encode("utf-8")),
        "source_bytes": len(text.encode("utf-8")),
        "worker_sha256": digest(worker.encode("utf-8")),
        "chunk_chars": chunk_chars,
        "protected": protected,
    }


def pack_section(
    job: Path,
    source: str,
    output: Path,
    *,
    chunk_chars: int = 600,
) -> dict[str, Any]:
    """Write new opt-in inputs; source fragments and existing plan stay untouched."""
    from .workflow import _editable_job

    job = job.resolve()
    _editable_job(job)
    output = _new_output(job, output)
    worker, manifest = _packet(job, source, chunk_chars)
    reader = lossless_reader(worker, chunk_chars)
    write_new(
        {
            output / "worker.wiki": worker.encode("utf-8"),
            output / "reader.jsonl": reader,
            output / "packet.json": json_bytes(manifest),
        }
    )
    return {
        "status": "worker_input_only",
        "output": output.relative_to(job).as_posix(),
        "source_sha256": manifest["source_sha256"],
        "worker_sha256": manifest["worker_sha256"],
        "protected_citations": len(manifest["protected"]),
        "source_bytes": manifest["source_bytes"],
        "worker_bytes": len(worker.encode("utf-8")),
        "limits": "Bibliography bytes only; notes remain translatable. Read full source/context. "
        "No semantic deduplication, citation-support approval or measured token savings.",
    }


def restore_section(job: Path, packet: str, translated: str, output: Path) -> dict[str, Any]:
    """Restore exact source metadata into a NEW candidate, never into root draft."""
    from .workflow import _editable_job

    job = job.resolve()
    _editable_job(job)
    output = _new_output(job, output)
    pinned = read_evidence(job, packet)
    manifest = pinned.data
    if (
        not isinstance(manifest, dict)
        or manifest.get("kind") != "citation_packet"
        or type(manifest.get("schema")) is not int
        or manifest["schema"] != 1
    ):
        raise GuardError("Invalid citation packet manifest.")
    # Recompute from original bytes, not caller-edited registry metadata.
    _, expected = _packet(job, manifest.get("source"), manifest.get("chunk_chars"))
    lossless_reader("", manifest.get("chunk_chars"))  # Validate even if no citations exist.
    if manifest != expected:
        raise GuardError("Citation packet/source changed; create fresh inputs, do not bypass.")
    path = evidence_path(job, translated)
    translated_bytes = path.read_bytes()
    text = translated_bytes.decode("utf-8")
    text = restore_markers(text, expected["protected"])
    report = {
        "schema": 1,
        "status": "candidate_only",
        "packet": pinned.name,
        "packet_sha256": pinned.sha256,
        "source_sha256": expected["source_sha256"],
        "translated": path.relative_to(job).as_posix(),
        "translated_sha256": digest(translated_bytes),
        "restored_sha256": digest(text.encode("utf-8")),
        "restored_citations": len(expected["protected"]),
        "editorial_review": "pending",
        "limits": "Only bibliography bytes restored. Claim alignment, notes, reference graph, "
        "local template support and whole-article review still required.",
    }
    write_new(
        {
            output / "section.wiki": text.encode("utf-8"),
            output / "restoration.json": json_bytes(report),
        }
    )
    return {"output": output.relative_to(job).as_posix(), **report}


def plan_sources(
    job: Path,
    secondary: str,
    output: Path,
    *,
    primary: str = "source.wiki",
    level: int = 2,
    chunk_chars: int = 600,
) -> dict[str, Any]:
    """Inventory primary/secondary sections for explicit editorial delta decisions.

    Equal headings suggest places to compare, not equivalence of claims. No source
    section is selected, deleted, classified as controversial or translated here.
    """
    from .workflow import _editable_job, _ranges, heading_ranges

    job = job.resolve()
    _editable_job(job)
    output = _new_output(job, output)
    paths = [evidence_path(job, name) for name in (primary, secondary)]
    if paths[0] == paths[1]:
        raise GuardError("Primary and secondary sources must be distinct files.")
    inventories, outputs = [], {}
    for role, path in zip(("primary", "secondary"), paths, strict=True):
        text = read_text(path)
        if not text.strip():
            raise GuardError("Cannot align an empty source.")
        lines = text.splitlines(keepends=True)
        sections = []
        for row in _ranges(text, heading_ranges(text, level)):
            fragment = "".join(lines[row["start"] - 1 : row["end"]])
            sections.append(
                {
                    **row,
                    "sha256": digest(fragment.encode("utf-8")),
                    "bytes": len(fragment.encode("utf-8")),
                }
            )
        inventories.append(
            {
                "path": path.relative_to(job).as_posix(),
                "sha256": digest(text.encode("utf-8")),
                "sections": sections,
            }
        )
        outputs[output / f"{role}-reader.jsonl"] = lossless_reader(text, chunk_chars)
    decisions = []
    for row in inventories[1]["sections"]:
        decisions.append(
            {
                "secondary_id": row["id"],
                "action": "unreviewed",
                "primary_ids": [],
                "reason": "",
                "exact_heading_candidates": [
                    base["id"]
                    for base in inventories[0]["sections"]
                    if base["heading"] == row["heading"]
                ],
                "exact_text_candidates": [
                    base["id"]
                    for base in inventories[0]["sections"]
                    if base["sha256"] == row["sha256"]
                ],
            }
        )
    manifest = {
        "schema": 1,
        "kind": "source_alignment",
        "status": "editorial_planning_only",
        "primary": inventories[0],
        "secondary": inventories[1],
        "decisions": decisions,
        "limits": "All secondary sections remain unreviewed. Headings/exact text are hints, "
        "not factual equivalence, merge decisions, omission authorization or review gates. "
        "Read both complete sources; primary base plus explicit secondary additions/conflicts.",
    }
    outputs[output / "alignment.json"] = json_bytes(manifest)
    write_new(outputs)
    return {
        "output": output.relative_to(job).as_posix(),
        "status": manifest["status"],
        "primary_sections": len(inventories[0]["sections"]),
        "secondary_sections": len(decisions),
        "unreviewed": len(decisions),
    }
