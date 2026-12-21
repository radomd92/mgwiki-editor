"""Durable, reviewed translation tips; job capture first, explicit promotion later."""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from difflib import get_close_matches
from pathlib import Path
from typing import Any

from .artifacts import evidence_path, read_evidence, write_new
from .core import GuardError, digest, json_bytes, now
from .memos import vocabulary_records

STATUSES = {"candidate", "reviewed", "rejected"}
SCOPES = {"general", "article"}
ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{2,80}$")
REQUIRED_TEXT = ("id", "domain", "source_language", "target_language", "problem", "guidance")


def _text(entry: dict[str, Any], key: str) -> str:
    value = entry.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > 4_000:
        raise GuardError(f"Translation-memory field needs concise text: {key}")
    return value.strip()


def validate_entry(entry: Any) -> dict[str, Any]:
    """Validate one reusable tip without treating the shared store as policy."""
    if not isinstance(entry, dict):
        raise GuardError("Translation-memory entry must be an object.")
    values = {key: _text(entry, key) for key in REQUIRED_TEXT}
    if "example" in entry:
        pair = entry["example"]
        if not isinstance(pair, dict) or set(pair) != {"source", "translation"}:
            raise GuardError("Expected one bilingual memory example.")
        for field in pair:
            _text(pair, field)
    if "preferred_terms" in entry:
        rows = entry["preferred_terms"]
        if not isinstance(rows, list) or not rows or any(not isinstance(row, dict) for row in rows):
            raise GuardError("Expected reviewed preferred terminology records.")
        values["preferred_terms"] = [
            {key: _text(row, key) for key in ("term", "sense", "expression")} for row in rows
        ]
        for raw, preferred in zip(rows, values["preferred_terms"], strict=True):
            if "avoid" in raw:
                forms = raw["avoid"]
                if not isinstance(forms, list):
                    raise GuardError("Expected a list of rejected spellings.")
                preferred["avoid"] = [_text({"form": form}, "form") for form in forms]
                if preferred["expression"].casefold() in {form.casefold() for form in forms}:
                    raise GuardError("Preferred expression also marked for avoidance.")
        if (entry.get("scope"), entry.get("status"), values["target_language"]) != (
            "general",
            "reviewed",
            "mg",
        ) or not entry.get("evidence"):
            raise GuardError(
                "Preferred terms require reviewed general Malagasy guidance and evidence."
            )
    if not ID_PATTERN.fullmatch(values["id"]):
        raise GuardError("Translation-memory ID must be filename-safe.")
    if entry.get("status") not in STATUSES:
        raise GuardError("Translation-memory status must be candidate/reviewed/rejected.")
    if entry.get("scope") not in SCOPES:
        raise GuardError("Translation-memory scope must be general/article.")
    evidence = entry.get("evidence", [])
    if not isinstance(evidence, list) or any(not isinstance(item, str) for item in evidence):
        raise GuardError("Translation-memory evidence must be a list of paths or URLs.")
    sections = entry.get("source_sections", [])
    if not isinstance(sections, list) or any(not isinstance(item, str) for item in sections):
        raise GuardError("Translation-memory source_sections must be a list of strings.")
    return {
        **entry,
        **values,
        "evidence": [item.strip() for item in evidence if item.strip()],
        "source_sections": [item.strip() for item in sections if item.strip()],
    }


def read_memory(job: Path, memory: Path) -> list[dict[str, Any]]:
    """Read one job-local memo; never accept a path outside the job."""
    job = job.resolve()
    memory = memory.resolve()
    if not memory.is_relative_to(job) or not memory.is_file():
        raise GuardError("Translation memory must be a file inside the job.")
    raw = memory.read_bytes()
    data = json.loads(raw.decode("utf-8"))
    if isinstance(data, dict):
        data = data.get("entries")
    if not isinstance(data, list) or any(not isinstance(row, dict) for row in data):
        raise GuardError("Translation memory must be a list or an entries wrapper.")
    entries = [validate_entry(row) for row in data]
    identifiers = [entry["id"] for entry in entries]
    if len(identifiers) != len(set(identifiers)):
        raise GuardError("Translation-memory IDs must be unique in one job.")
    return entries


def _evidence_ok(job: Path, item: str) -> bool:
    if re.match(r"^https?://", item):
        return True
    base = item.split("#", 1)[0]
    if not base:
        return False
    try:
        evidence_path(job, base)
    except GuardError:
        return False
    return True


def promote_memory(
    job: Path,
    memory: Path,
    output_dir: Path,
) -> dict[str, Any]:
    """Promote reviewed general tips only; never overwrite or edit article content."""
    job = job.resolve()
    entries = read_memory(job, memory)
    eligible = [
        entry for entry in entries if entry["status"] == "reviewed" and entry["scope"] == "general"
    ]
    skipped = [
        {"id": entry["id"], "reason": "not reviewed general guidance"}
        for entry in entries
        if entry["status"] != "reviewed" or entry["scope"] != "general"
    ]
    missing = [
        {"id": entry["id"], "evidence": item}
        for entry in eligible
        for item in entry["evidence"]
        if not _evidence_ok(job, item)
    ]
    if missing:
        raise GuardError("Translation-memory evidence is missing or escapes the job.")
    if not eligible:
        return {
            "schema": 1,
            "status": "nothing_to_promote",
            "job": str(job),
            "memory_sha256": digest(memory.read_bytes()),
            "promoted": [],
            "skipped": skipped,
        }
    output_dir = output_dir.resolve()
    outputs = {}
    vocabulary = None
    for entry in eligible:
        if "term_candidates" in entry or "vocabulary_sha256" in entry:
            raise GuardError("Derived terminology fields cannot be supplied in memory.")
        if "vocabulary_indices" in entry:
            indices = entry["vocabulary_indices"]
            if (
                entry["target_language"] != "mg"
                or not isinstance(indices, list)
                or not indices
                or any(type(i) is not int or i < 0 for i in indices)
                or len(set(indices)) != len(indices)
            ):
                raise GuardError("Expected distinct reviewed Malagasy vocabulary indices.")
            if vocabulary is None:
                vocabulary = read_evidence(job, "vocabulary.json")
                records = vocabulary_records(vocabulary.data)
            if entry.get("reviewed_vocabulary_sha256") != vocabulary.sha256:
                raise GuardError("Vocabulary changed since review; check selected senses again.")
            candidates = []
            for index in indices:
                if index >= len(records):
                    raise GuardError("Unknown vocabulary index.")
                row = records[index]
                files = row.get("evidence_files")
                if (
                    row.get("source_language") != entry["source_language"]
                    or row.get("domain") != entry["domain"]
                    or row.get("status") not in {"verified", "descriptive"}
                    or not isinstance(files, list)
                    or not files
                ):
                    raise GuardError(f"Ineligible vocabulary record: {index}")
                for name in files:
                    evidence_path(job, name)
                candidates.append(
                    {
                        "index": index,
                        "status": row["status"],
                        "term": _text(row, "source_term"),
                        "sense": _text(row, "source_sense"),
                        "expression": _text(row, "chosen_expression"),
                    }
                )
            entry["term_candidates"] = candidates
            entry["vocabulary_sha256"] = vocabulary.sha256
        path = output_dir / f"{entry['id']}.json"
        outputs[path] = json_bytes(
            {
                **entry,
                "source_job": job.name,
                "source_memory_sha256": digest(memory.read_bytes()),
                "promoted_at": now(),
            }
        )
    write_new(outputs)
    return {
        "schema": 1,
        "status": "promoted",
        "job": str(job),
        "memory_sha256": digest(memory.read_bytes()),
        "promoted": [path.stem for path in outputs],
        "skipped": skipped,
        "limits": "Advisory reviewed tips only. Not policy, dictionary evidence, source "
        "verification, or publication approval. Article-specific drafts are not copied.",
    }


def _memory_matches(root, database, domain, language, wanted):
    """Immutable SQLite snapshot of explicitly reviewed general guidance and examples."""
    if database.is_symlink():
        raise GuardError("Unsafe memory database path.")
    sources = {}
    for path in sorted(root.glob("*.json")):
        if path.is_symlink():
            raise GuardError("Unsafe memory entry path.")
        sources[path] = path.read_bytes()
    signature = digest(json_bytes({p.name: digest(raw) for p, raw in sources.items()}))
    with closing(sqlite3.connect(":memory:")) as db:
        if database.exists():
            db.deserialize(database.read_bytes())
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA query_only=ON")
            if db.execute("SELECT checksum FROM snapshot").fetchall() != [(signature,)]:
                raise GuardError("Shared memory changed; choose a fresh database path.")
        else:
            db.execute("CREATE TABLE snapshot(checksum TEXT)")
            db.execute("INSERT INTO snapshot VALUES (?)", (signature,))
            db.execute(
                "CREATE TABLE memory(domain TEXT, lang TEXT, source TEXT, id TEXT, kind TEXT)"
            )
            db.execute("CREATE INDEX by_source ON memory(domain, lang, source)")
            for path, raw in sources.items():
                entry = validate_entry(json.loads(raw))
                if (entry["scope"], entry["status"], entry["target_language"]) != (
                    "general",
                    "reviewed",
                    "mg",
                ):
                    continue
                if entry["id"] != path.stem:
                    raise GuardError("Invalid memory ID.")
                for kind, source in [
                    ("tip", entry["problem"]),
                    ("example", entry.get("example", {}).get("source")),
                ]:
                    if source:
                        db.execute(
                            "INSERT INTO memory VALUES (?,?,?,?,?)",
                            (entry["domain"], entry["source_language"], source, path.stem, kind),
                        )
            db.commit()
            write_new({database: db.serialize()})
        choices = [
            r[0]
            for r in db.execute(
                "SELECT DISTINCT source FROM memory WHERE domain=? AND lang=? ORDER BY source",
                (domain, language),
            )
        ]
        matches = []
        for query in sorted(wanted):
            if len(query) > 4000:
                raise GuardError("Split long memory queries.")
            near = (
                [query] if query in choices else get_close_matches(query, choices, n=2, cutoff=0.85)
            )
            for source in near:
                for ident, kind in db.execute(
                    "SELECT id,kind FROM memory WHERE domain=? AND lang=? AND source=? ORDER BY id",
                    (domain, language, source),
                ):
                    # The cache can suggest IDs, never author new guidance.
                    raw = sources[root / f"{ident}.json"]
                    entry = validate_entry(json.loads(raw))
                    original, target = (
                        (entry["problem"], entry["guidance"])
                        if kind == "tip"
                        else (entry["example"]["source"], entry["example"]["translation"])
                    )
                    if (
                        entry["scope"],
                        entry["status"],
                        entry["domain"],
                        entry["source_language"],
                        entry["target_language"],
                        entry["id"],
                        original,
                    ) != ("general", "reviewed", domain, language, "mg", ident, source):
                        raise GuardError("Invalid memory index hit.")
                    matches.append(
                        dict(
                            query=query,
                            source=source,
                            candidate=target,
                            exact=query == source,
                            kind=kind,
                            id=ident,
                            sha256=digest(raw),
                        )
                    )
    return matches


def term_index(
    root: Path,
    terms: Path,
    domain: str | None,
    language: str | None,
    *,
    database: Path | None = None,
) -> dict:
    """Return exact, sense-separated suggestions, never an automatic substitution."""
    requested = json.loads(terms.read_bytes())
    if not domain or not language or not isinstance(requested, list) or not requested:
        raise GuardError("Term matching needs domain, source language and a JSON term list.")
    if any(not isinstance(t, str) or not t.strip() for t in requested):
        raise GuardError("Terms must be nonempty strings.")
    return exact_term_index(root, set(requested), domain, language, database=database)


def exact_term_index(
    root: Path, wanted: set[str], domain: str, language: str, *, database: Path | None = None
) -> dict:
    """Look up exact source forms. Project preferences are not dictionary evidence."""
    matches = {}
    origins = {}
    rejected = {}
    if not root.is_dir():
        raise GuardError("Translation-memory directory is missing.")
    for path in sorted(root.glob("*.json")):
        if path.is_symlink():
            raise GuardError("Unsafe terminology entry path.")
        raw = path.read_bytes()
        entry = validate_entry(json.loads(raw))
        if (
            entry["scope"] != "general"
            or entry["status"] != "reviewed"
            or entry["source_language"] != language
            or entry["target_language"] != "mg"
            or entry["domain"] != domain
        ):
            continue
        candidates = entry.get("term_candidates", [])
        preferred = entry.get("preferred_terms", [])
        if not candidates and not preferred:
            continue
        if entry["id"] != path.stem or (
            candidates
            and (
                not isinstance(candidates, list)
                or not re.fullmatch(r"[a-f0-9]{64}", entry.get("vocabulary_sha256", ""))
                or entry["vocabulary_sha256"] != entry.get("reviewed_vocabulary_sha256")
            )
        ):
            raise GuardError(f"Invalid terminology provenance: {path.name}")
        rows = candidates + [
            {**row, "index": idx, "status": "project_preference"}
            for idx, row in enumerate(preferred)
        ]
        for row in rows:
            term = _text(row, "term")
            if term not in wanted:
                continue
            if row["status"] not in {"verified", "descriptive", "project_preference"}:
                raise GuardError("Unresolved term in shared memory.")
            origins[path.stem] = digest(raw)
            key = (term, _text(row, "sense"))
            options = matches.setdefault(key, {})
            options.setdefault(_text(row, "expression"), []).append(
                [path.stem, row["index"], row["status"]]
            )
            if row["status"] == "project_preference" and row.get("avoid"):
                rejected.setdefault(key, set()).update(row["avoid"])
    return {
        **(
            {"suggestions": _memory_matches(root, database, domain, language, wanted)}
            if database
            else {}
        ),
        "status": "advisory_only",
        "domain": domain,
        "source_language": language,
        "entry_sha256": origins,
        "matches": [
            {
                "term": term,
                "sense": sense,
                "options": options,
                "conflict": len(options) > 1,
                **({"avoid": sorted(rejected[term, sense])} if (term, sense) in rejected else {}),
            }
            for (term, sense), options in sorted(matches.items())
        ],
        "missing": sorted(wanted - {term for term, _ in matches}),
        "limits": "Origins: entry ID, record index, original status. Verify current sense and "
        "evidence independently; no status transfer, automatic substitutions or approval.",
    }


def knowledge_index(
    root: Path,
    *,
    domain: str | None = None,
    language: str | None = None,
    query: str | None = None,
) -> dict[str, Any]:
    """List compact shared tips; exact filters and substring search only."""
    entries, errors = [], []
    if not root.is_dir():
        raise GuardError("Translation-memory directory is missing.")
    for path in sorted(root.glob("*.json")):
        try:
            entry = validate_entry(json.loads(path.read_text(encoding="utf-8")))
        except (GuardError, json.JSONDecodeError) as exc:
            errors.append({"file": path.name, "error": str(exc)})
            continue
        if domain and entry["domain"] != domain:
            continue
        if language and language not in {entry["source_language"], entry["target_language"]}:
            continue
        haystack = " ".join(
            [entry["domain"], entry["problem"], entry["guidance"], entry.get("scope", "")]
        ).casefold()
        if query and query.casefold() not in haystack:
            continue
        entries.append(
            {
                "id": entry["id"],
                "domain": entry["domain"],
                "source_language": entry["source_language"],
                "target_language": entry["target_language"],
                "scope": entry.get("scope"),
                "problem": entry["problem"],
                "guidance": entry["guidance"],
                "source_job": entry.get("source_job"),
                "promoted_at": entry.get("promoted_at"),
            }
        )
    return {
        "schema": 1,
        "status": "advisory_only",
        "root": str(root),
        "match_count": len(entries),
        "entries": entries,
        "invalid_entries": errors,
        "limits": "Reviewed tips are reminders, not policy or verified facts. Confirm "
        "language, domain and evidence before reuse; never copy article prose.",
    }
