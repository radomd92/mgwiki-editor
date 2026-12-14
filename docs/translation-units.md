# Translation units — local workflow

For new local translations without local contributions, run
`python3 -m mgwiki_editor sections-plan --job runs/JOB --units`. Use the ordinary
reader protocol for rows without `unit_reader`, including unmasked sections,
complex nested refs, prose footnotes and infoboxes. Never replan an existing job.
Existing local merges and broker assignments keep their original protocol.

## Worker contract for `unit_reader` rows

Read assigned `units.json` and full `worker-reader.jsonl` for context. Rejoin
JSONL text before interpreting tokens. Only translate `units[].text`. Each
response starts on its own line in the assigned `section.wiki`, for example:

```text
<!--MGUNIT:0123456789ab-1-->== Biby mampinono ==
<!--MGUNIT:0123456789ab-2-->Mivelatra ny havokavoka rehefa mifoka rivotra.
```

Copy exact IDs, once each. Body may span lines. Omit `layout`, citation markers,
reference definitions and calls: Python inserts them at original boundaries.
Preserve meaning across clause boundaries. Translate wikitext links and captions,
keep media filenames, URLs and literal formulas. Retain normal notes and vocabulary
outputs. For follow-up edit only affected IDs. No worker CLI or new permissions.

## Coordinator

`python3 -m mgwiki_editor units-check --job runs/JOB --section ID` recomputes
progress from pinned inputs and current `section.wiki`. Omit `--section` for all.
Use `--output runs/JOB/unit-check-N.json` for a new checkpoint. Optional
`--memory evidence/terms.json` reads job-relative `knowledge-index --terms`
output for the relevant domain. Review sense options, never auto-substitute.

Nonzero exit: inspect error or retry IDs. Preserve good responses. Repair missing
or invalid units, structural losses, duplicate IDs and malformed headers before
assembly. Review numeric, measurement, English negation/modality, unchanged-text
and memory flags contextually. Log deliberate variants. After bounded repairs,
record unresolved IDs and evidence paths in deferred-issues.md for Build recovery.

`python3 -m mgwiki_editor sections-assemble --job runs/JOB --clean-archives`
rechecks source, layout and refs, emits candidate plus `unit-review.json` when
applicable and `archive-changes.json`. Inspect archive decisions, including lost
targets, page ranges and access dates. Unknown wrappers and complex templates may
need manual handling. Adopt only reviewed candidate bytes. Section response files
are intermediate; never publish them. Full editorial, raw, preview, citation,
metadata and save checks remain mandatory.
