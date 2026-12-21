"""Offline Malagasy transcription audit; reports candidates, never rewrites prose."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import mwparserfromhell
from mwparserfromhell.nodes import ExternalLink, Heading, Tag, Text, Wikilink
from mwparserfromhell.wikicode import Wikicode

from .artifacts import evidence_path, read_evidence
from .core import GuardError, digest, job_path
from .french_transcription import render_french_ipa
from .knowledge import exact_term_index

# Quotations, titles and identifiers may legitimately keep foreign geminates.
QUOTED = re.compile(r'"[^"\n]*"|“[^”\n]*”|«[^»\n]*»|‘[^’\n]*’')
BARE_URL = re.compile(r"https?://\S+")
WORD = re.compile(r"[^\W\d_]+", re.UNICODE)
GEMINATE = re.compile(r"([bcdfghjklmnpqrstvwxz])\1", re.IGNORECASE)

INLINE_TAGS = {"b", "strong", "span", "div", "p", "small", "sub", "sup"}
SKIPPED_TAGS = {
    "ref",
    "references",
    "nowiki",
    "math",
    "chem",
    "code",
    "pre",
    "syntaxhighlight",
    "source",
    "gallery",
    "timeline",
}
MEMORY_ROOT = Path("data/translation-memory/entries")


def _field(entry: dict, key: str) -> str:
    value = entry.get(key)
    if not isinstance(value, str) or not value.strip():
        raise GuardError(f"Transcription inventory requires {key}.")
    return value.strip()


def _strings(values: object, label: str) -> list[str]:
    if not isinstance(values, list) or any(
        not isinstance(value, str) or not value.strip() for value in values
    ):
        raise GuardError(f"Expected a list of nonempty strings for {label}.")
    return values


def transcription_records(job: Path, inventory: str, *, root: Path = MEMORY_ROOT) -> dict:
    """Resolve an inventory against local evidence and current exact memory hits."""
    job = job_path(job)
    pinned = read_evidence(job, inventory)
    data = pinned.data
    if not isinstance(data, dict) or not isinstance(data.get("terms"), list):
        raise GuardError("Expected a transcription inventory with a terms list.")
    names = _strings(data.get("proper_names", []), "proper_names")
    exceptions = _strings(data.get("name_exceptions", []), "name_exceptions")
    queries: dict[tuple[str, str], set[str]] = {}
    seen = set()
    for row in data["terms"]:
        if not isinstance(row, dict):
            raise GuardError("Expected a transcription inventory record.")
        lang, domain, term, sense = (
            _field(row, key) for key in ("source_language", "domain", "source_term", "sense")
        )
        key = (lang, domain, term, sense)
        if key in seen:
            raise GuardError(f"Duplicate transcription inventory record: {term!r}.")
        seen.add(key)
        queries.setdefault((lang, domain), set()).add(term)
        if "french" in row:
            queries.setdefault(("fr", domain), set()).add(_field(row, "french"))
    memory = {key: exact_term_index(root, terms, key[1], key[0]) for key, terms in queries.items()}
    results = []
    for row in data["terms"]:
        lang, domain, term, sense = (
            row[key].strip() for key in ("source_language", "domain", "source_term", "sense")
        )
        evidence = _strings(row.get("evidence"), "evidence")
        if not evidence:
            raise GuardError(f"Pin term and pronunciation evidence for {term!r}.")
        evidence_hashes = {path: digest(evidence_path(job, path).read_bytes()) for path in evidence}
        sources = {(lang, term)}
        if "french" in row:
            sources.add(("fr", row["french"].strip()))
        hits = []
        chosen = set()
        preferred = set()
        rejected = set(_strings(row.get("rejected_forms", []), "rejected_forms"))
        for language, word in sorted(sources):
            index = memory[language, domain]
            for hit in index["matches"]:
                if hit["term"] != word:
                    continue
                hits.append(
                    {
                        "language": language,
                        **hit,
                        "entry_sha256": {
                            origin[0]: index["entry_sha256"][origin[0]]
                            for origins in hit["options"].values()
                            for origin in origins
                        },
                    }
                )
                if hit["sense"] == sense:
                    chosen.update(hit["options"])
                    rejected.update(hit.get("avoid", []))
                    preferred.update(
                        expression
                        for expression, origins in hit["options"].items()
                        if any(origin[2] == "project_preference" for origin in origins)
                    )
        chosen = preferred or chosen
        if len(chosen) > 1:
            raise GuardError(
                f"Conflicting same-sense translation memory for {term!r}: {sorted(chosen)}."
            )

        rendering = None
        if chosen:
            (expression,) = chosen
            if "expression" in row and _field(row, "expression") != expression:
                raise GuardError(
                    f"Expression conflicts with same-sense translation memory: {term!r}."
                )
            method = "memory"
        elif "expression" in row:
            expression = _field(row, "expression")
            method = _field(row, "method")
            if method == "english-description":
                _field(row, "english_gloss")
            elif method != "established":
                raise GuardError(
                    "Use established or english-description for a reviewed expression."
                )
        else:
            _field(row, "french")
            rendering = render_french_ipa(_field(row, "ipa"))
            expression, method = rendering["expression"], "french-ipa"
        if any(value.casefold() == expression.casefold() for value in rejected):
            raise GuardError(f"Selected expression also listed as rejected: {expression!r}.")
        results.append(
            {
                "input": row,
                "expression": expression,
                "method": method,
                "rendering": rendering,
                "memory": hits,
                "rejected_forms": sorted(rejected),
                "evidence_sha256": evidence_hashes,
            }
        )
    return {
        "schema": 1,
        "inventory": pinned.name,
        "inventory_sha256": pinned.sha256,
        "terms": results,
        "proper_names": names,
        "name_exceptions": exceptions,
    }


def _visible(code: Wikicode) -> str:
    """Join transparent prose markup, with barriers at protected content and headings."""
    chunks = []
    for node in code.nodes:
        if isinstance(node, Text):
            chunks.append(BARE_URL.sub("\n", QUOTED.sub("\n", str(node))))
        elif isinstance(node, Heading):
            chunks.extend(("\n", _visible(node.title), "\n"))
        elif isinstance(node, Wikilink) and not re.match(
            r"^(?:file|image|sary|category|sokajy):", str(node.title).strip(), re.I
        ):
            chunks.append(_visible(node.text if node.text is not None else node.title))
        elif isinstance(node, Tag) and str(node.tag).casefold() in INLINE_TAGS:
            chunks.append(_visible(node.contents) if node.contents is not None else "\n")
        elif isinstance(node, Tag) and str(node.tag).casefold() in {"i", "em"}:
            # Keep italics opaque: original names, titles and quotes can be protected.
            chunks.append("\n")
        else:
            chunks.append("\n")
    return "".join(chunks)


def _record_findings(code: Wikicode, records: dict) -> list[dict]:
    text = _visible(code)
    findings = []
    for row in records["terms"]:
        expression = row["expression"]
        if not re.search(rf"(?<!\w){re.escape(expression)}(?!\w)", text, re.I):
            findings.append({"kind": "missing_recorded_expression", "word": expression})
        for form in row["rejected_forms"]:
            if re.search(rf"(?<!\w){re.escape(form)}(?!\w)", text, re.I):
                findings.append({"kind": "rejected_form", "word": form, "expected": expression})
    names = "|".join(
        re.escape(name)
        for name in sorted(records["proper_names"], key=lambda name: (-len(name), name))
    )
    if names:
        exceptions = {form.replace("’", "'") for form in records["name_exceptions"]}
        for match in re.finditer(rf"\b\w*n['’][ \t]+(?P<name>{names})(?!\w)", text):
            if match.group().replace("’", "'") not in exceptions:
                findings.append(
                    {
                        "kind": "missing_name_particle",
                        "word": match.group(),
                        "expected": "i " + match["name"],
                    }
                )
    for finding in findings:
        finding["status"] = "review_required"
    return findings


def transcribable_parts(code: Wikicode, path: str = "body") -> Iterator[tuple[str, str]]:
    """Visit new-prose text only; skip references, foreign-term italics and titles."""
    for index, node in enumerate(code.nodes):
        location = f"{path}/{index}"
        if isinstance(node, Text):
            yield location, str(node)
        elif isinstance(node, Heading):
            yield from transcribable_parts(node.title, location + "/heading")
        elif isinstance(node, Wikilink) and node.text is not None:
            yield from transcribable_parts(node.text, location + "/link-label")
        elif isinstance(node, ExternalLink) and node.title is not None:
            yield from transcribable_parts(node.title, location + "/link-label")
        elif isinstance(node, Tag):
            name = str(node.tag).casefold()
            if name in SKIPPED_TAGS or name in {"i", "em"}:
                continue
            if name in INLINE_TAGS and node.contents is not None:
                yield from transcribable_parts(node.contents, location + "/text")


def audit_transcription(
    draft: Path, *, job: Path | None = None, records: str | None = None
) -> dict[str, Any]:
    """Report possible geminated consonants and manual /o/, /u/ review items."""
    raw = draft.read_bytes()
    code = mwparserfromhell.parse(raw.decode("utf-8"))
    findings = []
    for location, text in transcribable_parts(code):
        masked = QUOTED.sub(lambda match: " " * len(match.group()), text)
        masked = BARE_URL.sub(lambda match: " " * len(match.group()), masked)
        for word_match in WORD.finditer(masked):
            word = word_match.group()
            doubled = GEMINATE.search(word)
            if not doubled:
                continue
            start = word_match.start()
            findings.append(
                {
                    "location": location,
                    "word": word,
                    "sequence": doubled.group(),
                    "capitalized": word[:1].isupper(),
                    "context": text[max(0, start - 60) : word_match.end() + 60],
                    "status": "review_required",
                }
            )
    pinned = None
    if job is not None and records is not None:
        pinned = read_evidence(job_path(job), records)
        if not isinstance(pinned.data, dict) or not isinstance(pinned.data.get("inventory"), str):
            raise GuardError("Invalid generated transcription records.")
        current = transcription_records(job, pinned.data["inventory"])
        if current != pinned.data:
            raise GuardError(
                "Stale transcription records: inventory, evidence, rules or memory changed."
            )
        findings.extend(_record_findings(code, current))
    elif job is not None or records is not None:
        raise GuardError("Use --job and --records together.")
    return {
        "schema": 1,
        "draft_path": str(draft),
        "draft_sha256": digest(raw),
        "finding_count": len(findings),
        "findings": findings,
        **({"records_sha256": pinned.sha256} if pinned else {}),
        "manual_checks": [
            "Confirm each new transcription maps the source /o/ sound to ô.",
            "Confirm each new transcription maps the source /u/ sound to o.",
            "Review geminated-consonant findings against the pinned source; "
            "protected quotations, titles, metadata, identifiers and URLs are skipped.",
        ],
        "limits": (
            "Reports geminates and, with records, validates the inventoried choices and names. "
            "Cannot infer pronunciation, find every new transcription, or certify grammar. "
            "Review established names and protected contexts. No automatic replacements or "
            "publication approval."
        ),
    }
