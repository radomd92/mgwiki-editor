"""CLI tools for the mgwiki-editor agent; machine results go to JSON, not article text."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

from .artifacts import write_new
from .batching import evidence_pin, evidence_verify, lookup_batch, offline_audit
from .budget import execution_report, source_section
from .citations import citation_audit
from .core import (
    SIZE_OPTIONS,
    TRANSLATION_LANGUAGES,
    Wiki,
    country_names,
    digest,
    initialize,
    json_bytes,
    lint_wikitext,
    lookup,
    prepare,
    publish,
)
from .knowledge import knowledge_index, promote_memory, term_index
from .licenses import file_name, license_evidence, license_report
from .links import build_link_map
from .memos import (
    dictionary_index,
    merge_vocabulary,
    pack_vocabulary,
    vocabulary_report,
    vocabulary_view,
)
from .metadata import metadata_audit
from .native import compare as native_compare
from .native import inventory as native_inventory
from .native import search as native_search
from .native import summary as native_summary
from .packets import pack_section, plan_sources, restore_section
from .publication import publication_candidates
from .reporting import report_summary
from .slicing import json_slice
from .terminology import audit_mathematical_terms
from .terminology_audit import audit_terminology
from .transcription import audit_transcription, transcription_records
from .units import unit_summary
from .usage import session_usage
from .vocabulary import vocabulary
from .workflow import assemble_sections, check_units, coverage_report, plan_sections


def parser() -> argparse.ArgumentParser:
    """Build explicit read, draft, review, and save operations."""
    root = argparse.ArgumentParser(description="Malagasy Wikipedia sandbox translation tools")
    commands = root.add_subparsers(dest="command", required=True)
    init = commands.add_parser(
        "init",
        help="Pin source, existing article, and sandbox; no live writes",
    )
    init.add_argument("--source-lang", required=True, choices=TRANSLATION_LANGUAGES)
    init.add_argument("--source-title", required=True)
    init.add_argument("--article-title", required=True)
    init.add_argument("--existing-title")
    init.add_argument(
        "--replace-sandbox", action="store_true",
        help="Draft from the published article; replace its exact sandbox, including redirects.",
    )
    init.add_argument("--job", type=Path, required=True)
    for key, help_text, aliases in (
        ("max_size_increase", "Hard maximum growth over mg mainspace", ["--max-growth"]),
        ("max_total_size", "Hard maximum final size", ["--max-chars"]),
        ("min_total_size", "Desired minimum final size", []),
        ("target_total_size", "Preferred final size; stop expansion when reached", []),
    ):
        init.add_argument(
            "--" + key.replace("_", "-"),
            "--" + key,
            *aliases,
            type=int,
            help=help_text,
        )
    budget = commands.add_parser("budget-check", help="Measure a budgeted draft offline")
    budget.add_argument("--job", type=Path, required=True)
    budget.add_argument("--outline", action="store_true", help="Include source priority order")
    budget.add_argument("--changes", action="store_true", help="Audit changed sections and links")
    budget.add_argument("--usage", type=Path, help="Job-specific session counter snapshot")
    budget.add_argument("--no-change", action="store_true", help="Report unchanged mainspace size")
    part = commands.add_parser("budget-section", help="Read pinned source outline or one section")
    part.add_argument("--job", type=Path, required=True)
    selection = part.add_mutually_exclusive_group(required=True)
    selection.add_argument("--outline", action="store_true")
    selection.add_argument("--index", type=int)
    part.add_argument("--dependency", action="store_true", help="Required citation or context")
    read = commands.add_parser("read", help="Read a Wikipedia mainspace page or Bot-Jagwar sandbox")
    read.add_argument("--lang", required=True)
    read.add_argument("--title", required=True)
    read.add_argument("--sandbox", action="store_true")
    read.add_argument("--output", type=Path)
    existing = commands.add_parser(
        "existing-article",
        help="Read-only size check for a source page's linked Malagasy article",
    )
    existing.add_argument("--lang", required=True)
    existing.add_argument("--title", required=True)
    existing.add_argument("--backlog-qid")
    existing.add_argument("--output", type=Path)
    candidates = commands.add_parser(
        "publication-candidates",
        help="Read latest 250 Bot-Jagwar contributions; queue sandbox drafts, never publish",
    )
    candidates.add_argument("--output", type=Path, required=True)
    dictionary = commands.add_parser("lookup", help="Read-only English/Malagasy Wiktionary lookup")
    dictionary.add_argument("--edition", choices=("en", "mg"), required=True)
    dictionary.add_argument("--word", required=True)
    dictionary.add_argument("--output", type=Path)
    countries = commands.add_parser(
        "countries",
        help="Read cached Malagasy country names from Sokajy:Firenena",
    )
    countries.add_argument(
        "--refresh",
        action="store_true",
        help="Explicitly refresh data/country-names.json through read-only Pywikibot",
    )
    vocab = commands.add_parser(
        "vocab",
        help="Query the math SQLite database read-only; not dictionary verification",
    )
    vocab.add_argument("--word", help="Case/accent-insensitive substring; omit to list all entries")
    vocab.add_argument("--language", choices=("fr", "mg"), default="fr")
    vocab.add_argument(
        "--exact",
        action="store_true",
        help="Match the complete normalized source label",
    )
    vocab.add_argument("--output", type=Path)
    audit = commands.add_parser(
        "vocab-audit",
        help="Find possible untranslated French math terms; report only, no editing",
    )
    audit.add_argument("--draft", type=Path, required=True)
    audit.add_argument("--output", type=Path)
    transcription = commands.add_parser(
        "transcription-audit",
        help="Review Malagasy transcription and optionally revalidate job records",
    )
    transcription.add_argument("--draft", type=Path, required=True)
    transcription.add_argument("--job", type=Path)
    transcription.add_argument("--records", help="Job-relative generated transcription record JSON")
    transcription.add_argument("--output", type=Path)
    transcription.add_argument(
        "--strict",
        action="store_true",
        help="Exit nonzero when candidates need review",
    )
    transcribe = commands.add_parser(
        "transcribe", help="Resolve reviewed terms and render simplified French IPA offline"
    )
    transcribe.add_argument("--job", type=Path, required=True)
    transcribe.add_argument("--inventory", required=True, help="Job-relative term inventory JSON")
    transcribe.add_argument("--output", type=Path)
    consistency = commands.add_parser(
        "terminology-audit",
        help="Reconcile vocabulary decisions with the assembled draft; report only",
    )
    consistency.add_argument("--job", type=Path, required=True)
    consistency.add_argument("--draft", type=Path, required=True)
    consistency.add_argument("--output", type=Path)
    consistency.add_argument(
        "--strict",
        action="store_true",
        help="Exit nonzero when candidates need review",
    )
    promote = commands.add_parser(
        "knowledge-promote",
        help="Promote reviewed general translation tips from a job; never edits articles",
    )
    promote.add_argument("--job", type=Path, required=True)
    promote.add_argument("--memory", type=Path, required=True)
    promote.add_argument(
        "--output-dir",
        type=Path,
        default=Path("data/translation-memory/entries"),
        help="Destination directory for new entry files",
    )
    knowledge = commands.add_parser(
        "knowledge-index",
        help="List shared reviewed translation tips; advisory only",
    )
    knowledge.add_argument(
        "--root",
        type=Path,
        default=Path("data/translation-memory/entries"),
    )
    knowledge.add_argument("--domain")
    knowledge.add_argument("--language")
    knowledge.add_argument(
        "--database", type=Path, help="SQLite snapshot for reviewed tips/examples with --terms"
    )
    search = knowledge.add_mutually_exclusive_group()
    search.add_argument("--query")
    search.add_argument("--terms", type=Path, help="JSON term list; requires --language, --domain")
    knowledge.add_argument("--output", type=Path)
    native_inventory_parser = commands.add_parser(
        "native-inventory",
        help="Fast raw wikitext inventory; Python validate/coverage remain authoritative",
    )
    native_inventory_parser.add_argument("--file", type=Path, required=True)
    native_inventory_parser.add_argument("--output", type=Path)
    native_compare_parser = commands.add_parser(
        "native-compare",
        help="Fast raw source/draft set comparison; not editorial approval",
    )
    native_compare_parser.add_argument("--source", type=Path, required=True)
    native_compare_parser.add_argument("--draft", type=Path, required=True)
    native_compare_parser.add_argument("--output", type=Path)
    native_summary_parser = commands.add_parser(
        "native-summary",
        help="Hash, size and duplicate-artifact scan for a job tree",
    )
    native_summary_parser.add_argument("--job", type=Path, required=True)
    native_summary_parser.add_argument("--output", type=Path)
    native_search_parser = commands.add_parser(
        "native-search",
        help="Bounded literal search across local job artifacts",
    )
    native_search_parser.add_argument("--job", type=Path, required=True)
    native_search_parser.add_argument("--query", required=True)
    native_search_parser.add_argument("--max-hits", type=int, default=200)
    native_search_parser.add_argument("--output", type=Path)
    vocabulary_merge = commands.add_parser(
        "vocabulary-merge",
        help="Merge root and section vocabulary into a new candidate; never overwrite",
    )
    vocabulary_merge.add_argument("--job", type=Path, required=True)
    vocabulary_merge.add_argument("--output", type=Path, required=True)
    validate = commands.add_parser(
        "validate",
        help="Offline structural lint; not translation review",
    )
    validate.add_argument("--draft", type=Path, required=True)
    section_plan = commands.add_parser(
        "sections-plan",
        help="Offline, non-overwriting section inputs from any pinned source",
    )
    section_plan.add_argument("--job", type=Path, required=True)
    section_plan.add_argument("--units", action="store_true", help="Plan protected prose units")
    units = commands.add_parser("units-check", help="Report per-unit repairs and review flags")
    units.add_argument("--job", type=Path, required=True)
    units.add_argument("--section")
    units.add_argument("--previous", help="Job-relative units-check checkpoint for review deltas")
    units.add_argument("--memory", help="Job-relative knowledge-index report")
    units.add_argument("--output", type=Path)
    section_plan.add_argument(
        "--ranges",
        type=Path,
        help="JSON inclusive line ranges; full coverage",
    )
    section_plan.add_argument("--level", type=int, choices=range(1, 7), default=2)
    section_plan.add_argument(
        "--no-mask-citations",
        action="store_true",
        help="Use raw section readers for manual citation editing (local plans only)",
    )
    section_plan.add_argument(
        "--group-max-bytes",
        type=int,
        help="Local default: separate first section, group up to 4 headings/16000 bytes; "
        "custom ranges and broker stay separate. Explicit byte cap uses legacy grouping; "
        "0 keeps one per heading",
    )
    source_plan = commands.add_parser(
        "sources-plan",
        help="Offline primary/secondary inventory; no automatic omissions",
    )
    source_plan.add_argument("--job", type=Path, required=True)
    source_plan.add_argument("--primary", default="source.wiki", help="Job-relative source")
    source_plan.add_argument("--secondary", required=True, help="Job-relative source")
    source_plan.add_argument("--level", type=int, choices=range(1, 7), default=2)
    source_plan.add_argument("--chunk-chars", type=int, default=600)
    source_plan.add_argument("--output", type=Path, required=True, help="New directory inside job")
    section_pack = commands.add_parser(
        "section-pack",
        help="Offline protected bibliography + lossless worker reader",
    )
    section_pack.add_argument("--job", type=Path, required=True)
    section_pack.add_argument("--source", required=True, help="Job-relative section source")
    section_pack.add_argument("--chunk-chars", type=int, default=600)
    section_pack.add_argument("--output", type=Path, required=True, help="New directory inside job")
    section_restore = commands.add_parser(
        "section-restore",
        help="Restore exact bibliography into a new section candidate",
    )
    section_restore.add_argument("--job", type=Path, required=True)
    section_restore.add_argument("--packet", required=True, help="Job-relative packet.json")
    section_restore.add_argument("--translated", required=True, help="Job-relative worker output")
    section_restore.add_argument(
        "--output",
        type=Path,
        required=True,
        help="New directory inside job",
    )
    assemble = commands.add_parser(
        "sections-assemble",
        help="Offline candidate only; root draft and review gates unchanged",
    )
    assemble.add_argument("--job", type=Path, required=True)
    assemble.add_argument("--clean-archives", action="store_true")
    assemble.add_argument(
        "--output",
        type=Path,
        help="New directory inside job; default: job/assembly",
    )
    assemble.add_argument(
        "--native-citations",
        action="store_true",
        help="Literal citation fields; preserve every populated metadata field",
    )
    assemble.add_argument(
        "--link-map",
        help="Job-relative map from links-build; opt-in prose mapping",
    )
    coverage = commands.add_parser(
        "coverage",
        help="Offline raw-markup inventory/differences; not editorial approval",
    )
    coverage.add_argument("--job", type=Path, required=True)
    coverage.add_argument("--draft", type=Path, required=True)
    coverage.add_argument("--output", type=Path)
    citations = commands.add_parser(
        "citation-audit",
        help="Offline short-citation/antecedent candidates; never repairs",
    )
    citations.add_argument("--job", type=Path, required=True)
    citations.add_argument("--draft", default="draft.wiki", help="Job-relative draft path")
    citations.add_argument("--output", type=Path)
    templates = commands.add_parser("template-info", help="Pin current mgwiki template bodies")
    templates.add_argument("--title", action="append", required=True, dest="titles")
    templates.add_argument("--output", type=Path)
    metadata = commands.add_parser(
        "metadata-audit",
        help="Offline file/template evidence gaps; no license approval",
    )
    metadata.add_argument("--job", type=Path, required=True)
    metadata.add_argument("--draft", default="draft.wiki", help="Job-relative draft path")
    metadata.add_argument("--evidence", action="append", default=[])
    metadata.add_argument("--output", type=Path)
    license_check = commands.add_parser(
        "license-report",
        help="Pinned image rights/attribution/version evidence; never approves",
    )
    license_check.add_argument("--job", type=Path, required=True)
    license_check.add_argument("--evidence", required=True, help="Job-relative API metadata JSON")
    license_check.add_argument("--filename", required=True, help="Exact bare filename")
    license_check.add_argument("--output", type=Path)
    license_capture = commands.add_parser(
        "license-evidence",
        help="Read image rights metadata using existing Wikipedia credentials",
    )
    license_capture.add_argument("--filename", required=True, help="Exact bare filename")
    license_capture.add_argument("--output", type=Path)
    links = commands.add_parser(
        "links-build",
        help="Offline interlanguage map from explicit cached Wikipedia batches",
    )
    links.add_argument("--job", type=Path, required=True)
    links.add_argument("--source-lang", required=True)
    links.add_argument(
        "--evidence",
        action="append",
        required=True,
        help="Job-relative cached langlink response; repeat for batches",
    )
    links.add_argument(
        "--local-evidence",
        action="append",
        default=[],
        help="Job-relative cached Malagasy query.pages; required for colon-target namespace proof",
    )
    links.add_argument("--output", type=Path)
    index = commands.add_parser(
        "dictionary-index",
        help="Offline exact-word index; retains missing/failed lookup statuses",
    )
    index.add_argument("--job", type=Path, required=True)
    index.add_argument(
        "--lookup",
        action="append",
        required=True,
        help="Job-relative lookup JSON; repeat for multiple replies",
    )
    index.add_argument("--output", type=Path)
    memo = commands.add_parser(
        "vocabulary-report",
        help="Offline sense groups/conflicts; statuses and memos unchanged",
    )
    memo.add_argument("--job", type=Path, required=True)
    memo.add_argument("--vocabulary", required=True, help="Job-relative vocabulary JSON")
    memo.add_argument("--lookup", action="append", default=[], help="Job-relative lookup JSON")
    memo.add_argument("--output", type=Path)
    view = commands.add_parser(
        "vocabulary-view",
        help="Offline paginated current decisions; not evidence validation",
    )
    view.add_argument("--job", type=Path, required=True)
    view.add_argument("--vocabulary", default="vocabulary.json", help="Job-relative memo path")
    view.add_argument("--offset", type=int, default=0)
    view.add_argument("--limit", type=int, default=20)
    view.add_argument("--section", help="Exact section_id filter")
    view.add_argument("--term", help="Exact source_term filter; never merges senses")
    view.add_argument(
        "--include-evidence",
        action="store_true",
        help="Include direct evidence paths/archive pointers for selected records",
    )
    view.add_argument("--output", type=Path)
    pack = commands.add_parser(
        "vocabulary-pack",
        help="New lean candidate + lossless auxiliary archive; no adoption",
    )
    pack.add_argument("--job", type=Path, required=True)
    pack.add_argument("--vocabulary", required=True, help="Job-relative vocabulary list")
    pack.add_argument("--output", type=Path, required=True, help="New directory inside job")
    slice_view = commands.add_parser(
        "json-slice",
        help="Bounded page of one job-relative JSON array; keeps large evidence out of context",
    )
    slice_view.add_argument("--job", type=Path, required=True)
    slice_view.add_argument("--path", required=True, help="Job-relative JSON file")
    slice_view.add_argument("--key", help="Exact key path to an array; default root array")
    slice_view.add_argument("--offset", type=int, default=0)
    slice_view.add_argument("--limit", type=int, default=20)
    slice_view.add_argument(
        "--field",
        action="append",
        default=[],
        help="Keep only this field per item; repeat for several",
    )
    slice_view.add_argument("--output", type=Path)
    usage = commands.add_parser(
        "session-usage",
        help="Offline OpenCode session-counter JSON; never queries live server",
    )
    usage.add_argument("--input", type=Path, required=True, help="Session list/API data response")
    usage.add_argument(
        "--session", action="append", default=[], help="Exact ID; default roots only"
    )
    usage.add_argument("--output", type=Path)
    usage.add_argument("--translated-words", type=int)
    usage.add_argument("--published-articles", type=int)
    batch = commands.add_parser(
        "lookup-batch",
        help="Serial per-word dictionary lookups in one turn",
    )
    batch.add_argument("--edition", choices=("en", "mg"), required=True)
    batch.add_argument("--word", action="append", required=True)
    batch.add_argument("--job", type=Path, required=True)
    batch.add_argument(
        "--output-dir",
        type=Path,
        required=True,
        help="New directory inside job; one evidence file per word",
    )
    batch.add_argument("--output", type=Path, help="Batch manifest")
    batch.add_argument("--reuse-index", help="Applicable job-relative dictionary-index report")
    audit_bundle = commands.add_parser(
        "offline-audit",
        help="Deterministic local checks in one turn; separate reports",
    )
    audit_bundle.add_argument("--job", type=Path, required=True)
    audit_bundle.add_argument("--draft", default="draft.wiki", help="Job-relative draft path")
    audit_bundle.add_argument("--evidence", action="append", default=[])
    audit_bundle.add_argument("--vocab-audit", action="store_true")
    audit_bundle.add_argument("--reuse", nargs=2, metavar=("JOB_RELATIVE_MANIFEST", "SHA256"))
    audit_bundle.add_argument("--output", type=Path, required=True, help="Audit manifest")
    pin = commands.add_parser(
        "evidence-pin",
        help="Pin exact artifact digests before targeted edits",
    )
    pin.add_argument("--job", type=Path, required=True)
    pin.add_argument("--artifact", action="append", required=True, help="Job-relative path")
    pin.add_argument("--output", type=Path, required=True, help="New pin file inside job")
    verify = commands.add_parser(
        "evidence-verify",
        help="Recheck a pin; never modify artifacts",
    )
    verify.add_argument("--job", type=Path, required=True)
    verify.add_argument("--pin", required=True, help="Job-relative pin file")
    verify.add_argument("--output", type=Path)
    for operation in (
        read,
        candidates,
        dictionary,
        vocab,
        audit,
        coverage,
        citations,
        metadata,
        license_check,
        license_capture,
        links,
        index,
        memo,
        view,
        usage,
        batch,
        audit_bundle,
        templates,
        pin,
        slice_view,
    ):
        operation.add_argument(
            "--summary",
            action="store_true",
            help="Require --output; save complete JSON, print only hash/signals/counts",
        )
    broker = commands.add_parser("broker", help="Scoped broker operation; no raw HTTP/shell")
    broker.add_argument("--socket", type=Path, required=True)
    broker.add_argument("--capability-file", type=Path, required=True)
    broker.add_argument("--action", required=True)
    broker.add_argument("--arguments", type=Path, required=True)
    for command in ("prepare", "publish"):
        operation = commands.add_parser(
            command,
            help="Render proposal"
            if command == "prepare"
            else "Autonomously save an exact prepared proposal to sandbox",
        )
        operation.add_argument("--job", type=Path, required=True)
        if command == "publish":
            operation.add_argument(
                "--approve",
                help="Optional proposal SHA-256; autonomous mode does not require it",
            )
    return root


def main(argv: list[str] | None = None) -> int:
    """Dispatch one tool, returning nonzero for all failed gates or remote failures."""
    args = parser().parse_args(argv)
    try:
        if getattr(args, "summary", False):
            if args.output is None:
                raise ValueError("--summary requires --output; complete evidence must be retained.")
            if args.output.exists() or args.output.is_symlink():
                raise ValueError(f"Output exists; preserve it: {args.output}")
        broker_socket = os.getenv("MGWIKI_BROKER_SOCKET")
        capfile = os.getenv("MGWIKI_CAPABILITY_FILE")
        if args.command == "broker":
            from .broker import loads
            from .control import client

            result = client(
                args.socket, args.capability_file, args.action, loads(args.arguments.read_bytes())
            )
            print(json.dumps(result, ensure_ascii=True, indent=2))
            return 0 if result.get("ok") else 1
        if broker_socket or capfile:
            if args.command in {"budget-check", "budget-section"} or (
                args.command == "init"
                and any(getattr(args, key) is not None for key in SIZE_OPTIONS)
            ):
                raise ValueError("Character budgets unsupported by configured broker; no fallback.")
            if getattr(args, "backlog_qid", None) or os.getenv("MGWIKI_BACKLOG_JOB"):
                raise ValueError("Backlog preflight unsupported by configured broker; no fallback.")
            if not broker_socket or not capfile:
                raise ValueError("Both broker socket and capability file required; no fallback.")
            if args.command in {
                "vocabulary-view",
                "vocabulary-pack",
                "session-usage",
                "lookup-batch",
                "offline-audit",
                "transcription-audit",
                "transcribe",
                "terminology-audit",
                "knowledge-promote",
                "knowledge-index",
                "native-inventory",
                "native-compare",
                "native-summary",
                "native-search",
                "vocabulary-merge",
                "evidence-pin",
                "evidence-verify",
                "json-slice",
                "publication-candidates",
                "sources-plan",
                "section-pack",
                "section-restore",
                "units-check",
            }:
                raise ValueError(f"{args.command} unsupported by configured broker; no fallback.")
            if args.command in {
                "init",
                "read",
                "existing-article",
                "lookup",
                "countries",
                "prepare",
                "publish",
                "sections-plan",
                "sections-assemble",
                "vocab",
                "vocab-audit",
                "coverage",
                "links-build",
                "dictionary-index",
                "vocabulary-report",
                "citation-audit",
                "template-info",
                "metadata-audit",
                "license-report",
                "license-evidence",
            }:
                return _broker_dispatch(args, Path(broker_socket), Path(capfile))
        remote_commands = {
            "init",
            "budget-section",
            "read",
            "existing-article",
            "countries",
            "prepare",
            "publish",
            "license-evidence",
            "publication-candidates",
            "template-info",
        }
        wiki = Wiki() if args.command in remote_commands else None
        cron_job = os.getenv("MGWIKI_BACKLOG_JOB")
        scoped = (
            cron_job
            and getattr(args, "job", None)
            and args.job.absolute() == Path(cron_job).absolute()
        )
        if scoped and args.command == "init" and not args.job.exists():
            from .backlog import destination_status, signal

            check = destination_status(wiki, args.article_title)
            if check.get("finished"):
                signal(check)
                raise ValueError("Backlog destination already handled; stop without editing.")
        if args.command == "init":
            limits = {
                key: value for key in SIZE_OPTIONS if (value := getattr(args, key)) is not None
            }
            result = initialize(
                wiki,
                args.job,
                args.source_lang,
                args.source_title,
                args.article_title,
                args.existing_title,
                replace_sandbox=args.replace_sandbox,
                **limits,
            )
            result = {
                "job": str(args.job),
                "destination": result["destination"],
                "status": "draft_only",
                "source_url": result["source"]["url"],
                "infobox_candidate": result.get("infobox_candidate"),
            }
            if limits:
                result["budget"] = execution_report(args.job)
        elif args.command == "budget-section":
            result = source_section(wiki, args.job, args.index, args.dependency)
        elif args.command == "budget-check":
            result = execution_report(
                args.job,
                outline=args.outline,
                changes=args.changes,
                usage=args.usage,
                no_change=args.no_change,
            )
            print(json.dumps(result, ensure_ascii=True, indent=2))
            return int(not result["fits"])
        elif args.command == "lookup":
            result = lookup(args.edition, args.word)
        elif args.command == "publication-candidates":
            if args.output.exists() or args.output.is_symlink():
                raise ValueError(f"Output exists; preserve it: {args.output}")
            result = publication_candidates(wiki)
        elif args.command == "countries":
            result = country_names(wiki, refresh=args.refresh)
        elif args.command == "vocab":
            result = vocabulary(args.word, language=args.language, exact=args.exact)
        elif args.command == "vocab-audit":
            result = audit_mathematical_terms(args.draft)
        elif args.command == "transcription-audit":
            result = audit_transcription(args.draft, job=args.job, records=args.records)
        elif args.command == "transcribe":
            result = transcription_records(args.job, args.inventory)
        elif args.command == "terminology-audit":
            result = audit_terminology(args.job, args.draft)
        elif args.command == "knowledge-promote":
            result = promote_memory(args.job, args.memory, args.output_dir)
        elif args.command == "knowledge-index" and args.terms:
            result = term_index(
                args.root, args.terms, args.domain, args.language, database=args.database
            )
        elif args.command == "knowledge-index":
            if args.database:
                raise ValueError("--database requires --terms")
            result = knowledge_index(
                args.root,
                domain=args.domain,
                language=args.language,
                query=args.query,
            )
        elif args.command == "native-inventory":
            result = native_inventory(args.file)
        elif args.command == "native-compare":
            result = native_compare(args.source, args.draft)
        elif args.command == "native-summary":
            result = native_summary(args.job)
        elif args.command == "native-search":
            result = native_search(args.job, args.query, max_hits=args.max_hits)
        elif args.command == "vocabulary-merge":
            result = merge_vocabulary(args.job, args.output)
        elif args.command == "sections-plan":
            result = plan_sections(
                args.job,
                ranges=args.ranges,
                level=args.level,
                group_max_bytes=args.group_max_bytes,
                mask_citations=not args.no_mask_citations,
                units=args.units,
            )
        elif args.command == "units-check":
            result = check_units(args.job, args.section, args.memory, args.previous)
            if args.output:
                write_new({args.output: json_bytes(result)})
            print(json.dumps(unit_summary(result), separators=(",", ":")))
            return int(bool(result["retry_count"]))
        elif args.command == "sources-plan":
            result = plan_sources(
                args.job,
                args.secondary,
                args.output,
                primary=args.primary,
                level=args.level,
                chunk_chars=args.chunk_chars,
            )
        elif args.command == "section-pack":
            result = pack_section(args.job, args.source, args.output, chunk_chars=args.chunk_chars)
        elif args.command == "section-restore":
            result = restore_section(args.job, args.packet, args.translated, args.output)
        elif args.command == "sections-assemble":
            result = assemble_sections(
                args.job,
                output=args.output,
                native_citations=args.native_citations,
                clean_archives=args.clean_archives,
                link_map=args.link_map,
            )
        elif args.command == "coverage":
            result = coverage_report(args.job, args.draft)
        elif args.command == "citation-audit":
            result = citation_audit(args.job, args.draft)
        elif args.command == "template-info":
            result = wiki.template_metadata(args.titles)
        elif args.command == "metadata-audit":
            result = metadata_audit(args.job, args.evidence, args.draft)
        elif args.command == "license-report":
            result = license_report(args.job, args.evidence, args.filename)
        elif args.command == "license-evidence":
            filename = file_name(args.filename)
            result = license_evidence(filename, wiki.file_metadata(filename))
            result.update(
                origin="wiki_image_info_read",
                source_api="https://mg.wikipedia.org/w/api.php",
                captured_at=time.time(),
            )
        elif args.command == "links-build":
            result = build_link_map(
                args.job,
                args.evidence,
                args.source_lang,
                local_files=args.local_evidence,
            )
        elif args.command == "dictionary-index":
            result = dictionary_index(args.job, args.lookup)
        elif args.command == "vocabulary-report":
            result = vocabulary_report(args.job, args.vocabulary, args.lookup)
        elif args.command == "vocabulary-view":
            result = vocabulary_view(
                args.job,
                args.vocabulary,
                offset=args.offset,
                limit=args.limit,
                section=args.section,
                term=args.term,
                include_evidence=args.include_evidence,
            )
        elif args.command == "vocabulary-pack":
            result = pack_vocabulary(args.job, args.vocabulary, args.output)
        elif args.command == "json-slice":
            result = json_slice(
                args.job,
                args.path,
                key=args.key,
                offset=args.offset,
                limit=args.limit,
                fields=args.field,
            )
        elif args.command == "session-usage":
            raw = args.input.read_bytes()
            result = session_usage(
                json.loads(raw),
                sessions=args.session,
                words=args.translated_words,
                published=args.published_articles,
            )
            result["source"] = {"path": str(args.input), "sha256": digest(raw)}
        elif args.command == "lookup-batch":
            result = lookup_batch(
                args.edition, args.word, args.job, args.output_dir, reuse_index=args.reuse_index
            )
        elif args.command == "offline-audit":
            if scoped and args.draft == "draft.wiki" and not args.reuse:
                from .backlog import clean_before_audit

                if clean_before_audit(args.job):
                    print("Finalized terminal newline before backlog audit.", file=sys.stderr)
            result = offline_audit(
                args.job,
                args.draft,
                args.output,
                evidence=args.evidence,
                vocab_audit=args.vocab_audit,
                reuse=tuple(args.reuse) if args.reuse else None,
            )
            if result["failed_checks"]:
                # Reports are retained; a failed check must not read as success.
                print(json.dumps(result, ensure_ascii=True, indent=2))
                return 1
        elif args.command == "evidence-pin":
            result = evidence_pin(args.job, args.artifact, args.output)
        elif args.command == "evidence-verify":
            result = evidence_verify(args.job, args.pin)
        elif args.command == "read":
            result = wiki.snapshot(args.lang, args.title, sandbox=args.sandbox)
        elif args.command == "existing-article":
            if args.backlog_qid:
                from .backlog import preflight

                result = preflight(wiki, args.lang, args.title, args.backlog_qid)
            else:
                result = wiki.existing_article(args.lang, args.title)
        elif args.command == "validate":
            errors = lint_wikitext(args.draft.read_bytes().decode("utf-8"))
            print(json.dumps({"valid": not errors, "errors": errors}, ensure_ascii=True))
            return int(bool(errors))
        elif args.command == "prepare":
            if scoped and (args.job / "draft.wiki").read_bytes().endswith((b"\n", b"\r")):
                raise ValueError("Trailing newline: finalize draft before review and rerun audits.")
            result = prepare(wiki, args.job)
        else:
            result = publish(wiki, args.job, args.approve)
        if getattr(args, "output", None) and args.command not in {
            "sections-assemble",
            "vocabulary-pack",
            "evidence-pin",
            "vocabulary-merge",
            "sources-plan",
            "section-pack",
            "section-restore",
        }:
            write_new({args.output: json_bytes(result)})
            if args.command == "offline-audit" and not args.summary:
                result = {
                    **result,
                    "manifest": str(args.output),
                    "sha256": digest(json_bytes(result)),
                }
                if args.reuse:
                    result["reused"] = [r["check"] for r in result["checks"] if r["reused"]]
                    result["checks"] = [r for r in result["checks"] if not r["reused"]]
                    result.pop("reuse")
        strict_audit = (
            args.command in {"transcription-audit", "terminology-audit"}
            and getattr(args, "strict", False)
            and result.get("finding_count", 0) > 0
        )
        if getattr(args, "summary", False):
            result = report_summary(args.command, result, args.output)
        # JSON escapes preserve Unicode even on ASCII/Latin-1 terminal streams.
        # Local evidence files remain UTF-8; printing must not turn a successful
        # lookup/prepare/save into an apparent failure after its side effects.
        print(json.dumps(result, ensure_ascii=True, indent=2))
        return int(strict_audit)
    except Exception as exc:
        # A failed save may already have reached Wikimedia: retain the unconfirmed receipt.
        if os.getenv("MGWIKI_BACKLOG_JOB") and args.command != "publish":
            from .backlog import record_transient

            record_transient(exc)
        print(
            json.dumps({"error": type(exc).__name__, "message": str(exc)}, ensure_ascii=True),
            file=sys.stderr,
        )
        return 1


def _broker_dispatch(args, socket: Path, capfile: Path) -> int:
    """Compatible CLI surface; scoped run identity cannot be replaced by caller flags."""
    from .control import client

    if getattr(args, "job", None) is not None:
        status = client(socket, capfile, "status", {})
        if not status.get("ok"):
            print(json.dumps(status, ensure_ascii=True))
            return 1
        if args.job.name != status["result"]["run"]:
            raise ValueError("CLI job does not match broker capability run.")
    parameters = {}
    if args.command == "init":
        manifest = {
            "intent": status["result"]["intent"],
            "source_language": args.source_lang,
            "source_title": args.source_title,
            "article_title": args.article_title,
        }
        if args.existing_title is not None:
            manifest["existing_title"] = args.existing_title
        if args.replace_sandbox:
            manifest["replace_sandbox"] = True
        parameters = {"expected_manifest": manifest}
    elif args.command == "read":
        parameters = {"language": args.lang, "title": args.title, "sandbox": args.sandbox}
    elif args.command == "existing-article":
        parameters = {"language": args.lang, "title": args.title}
    elif args.command == "lookup":
        parameters = {"edition": args.edition, "word": args.word}
    elif args.command == "countries":
        parameters = {"refresh": args.refresh}
    elif args.command == "sections-plan":
        if args.units:
            raise ValueError("Broker unit plans unsupported; no fallback.")
        if args.ranges is not None:
            raise ValueError("Broker plans full pinned source; custom ranges unsupported.")
        if args.group_max_bytes:
            raise ValueError("Broker plans ungrouped sections; group in a local plan.")
        parameters = {"level": args.level}
    elif args.command == "sections-assemble":
        if args.native_citations or args.link_map or args.output or args.clean_archives:
            raise ValueError("Broker assembles accepted native fragments; correct workers first.")
    elif args.command == "vocab":
        parameters = {"word": args.word, "language": args.language, "exact": args.exact}
    elif args.command == "vocab-audit":
        parameters = {"draft": args.draft.as_posix()}
        # No caller-selected absolute broker paths. Use explicit broker-relative command if needed.
        if args.draft.is_absolute() or ".." in args.draft.parts:
            raise ValueError("Broker audit draft must be job-relative.")
    elif args.command == "links-build":
        parameters = {
            "source_language": args.source_lang,
            "evidence": args.evidence,
            "local_evidence": args.local_evidence,
        }
    elif args.command == "citation-audit":
        parameters = {"draft": args.draft}
    elif args.command == "template-info":
        parameters = {"titles": args.titles}
    elif args.command == "metadata-audit":
        parameters = {"draft": args.draft, "evidence": args.evidence}
    elif args.command == "license-report":
        parameters = {"evidence": args.evidence, "filename": args.filename}
    elif args.command == "license-evidence":
        parameters = {"filename": args.filename}
    elif args.command == "dictionary-index":
        parameters = {"lookups": args.lookup}
    elif args.command == "vocabulary-report":
        parameters = {"lookups": args.lookup, "vocabulary": args.vocabulary}
    elif args.command == "coverage":
        if args.draft.absolute() != args.job.absolute() / "draft.wiki":
            raise ValueError("Broker coverage examines scoped job draft.wiki only.")
    if args.command == "publish" and args.approve is not None:
        # Optional digest pin remains useful; broker still independently verifies exact proposal.
        proposal = client(socket, capfile, "artifact", {"name": "proposal.json"})
        if (
            not proposal.get("ok")
            or json.loads(proposal["result"]["content"])["digest"] != args.approve
        ):
            raise ValueError("Approval/digest does not match broker proposal.")
    aliases = {"sections-plan": "plan", "sections-assemble": "assemble"}
    action = aliases.get(args.command, args.command)
    response = client(socket, capfile, action, parameters)
    if response.get("ok") and getattr(args, "output", None):
        write_new({args.output: json_bytes(response["result"])})
        if getattr(args, "summary", False):
            response = {
                **response,
                "result": report_summary(
                    args.command,
                    response["result"],
                    args.output,
                ),
            }
    print(json.dumps(response, ensure_ascii=True, indent=2))
    return 0 if response.get("ok") else 1
