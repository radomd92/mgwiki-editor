# Token-efficient workflow

Scope: new work. Existing jobs/artifacts untouched; no bulk migrations. No model
or reasoning downgrade. Article prose never shortened for token targets.

## Ownership/context

- Multi-article request → mgwiki-editor queue only → fresh mgwiki-article session
  per article → offline mgwiki-section workers. Single article may stay in primary.
- Up to six article coordinators active. Dispatch independent children in the
  background before awaiting completions; replenish each free slot rather than
  waiting for a whole wave. A slow/blocked/deferred job stops only its dependencies,
  never siblings. Keep same child/owner on continuation; no status polling.
- Long paced CLI/batch work: explicit shell timeout up to 7200000 ms, or background
  execution with automatic completion notification. Default 120-second shell limit
  is not an article budget. Timeout/lost response never authorizes save replay.
- Queue manifest: original article request/limits, job path, article session ID,
  status, blockers, confirmed receipt, source/deferred memory paths. No article
  bodies, complete reports or cross-article transcripts. No duplicate active owner.
- Conversation is scratch state; artifacts are the record. Persist handoffs,
  review evidence and blockers to disk as work proceeds, compact between stages,
  and re-read required pinned artifacts after compaction. A compacted summary is
  never review evidence or a save receipt.
- Existing batch continuation: finish any active operation safely, persist exact
  state/uncertain-save limits, transfer ownership explicitly before fresh child.
  Do not fork an active or uncertain operation. Missing essential handoff → retain
  work/defer; never infer a successful save from child/session completion.
- Article coordinator reads complete source/existing/sandbox and full required
  skills/guides. Section workers read the marked offline block at the start of
  `docs/mgwiki-editor-policy.md`, their role prompt, style + vocab and both full
  local style references once per session. Do not paste coordinator policy into
  assignments. Provide all article-specific decisions and evidence paths.
- Group coherent short subsections/appendices where dependencies permit. Never
  whole-article generation. Preserve planned lead/body/appendix/local coverage.
  Local CLI `sections-plan` keeps the first section separate and groups up to four
  adjacent remaining plan entries within 16,000 UTF-8 bytes. Larger sections stay
  intact. Before planning, use `--ranges` for sensitive, dense, unrelated or
  dependency-heavy material needing separate review. Custom ranges and broker
  plans stay separate by default. `--group-max-bytes 0` disables grouping; an
  explicit positive cap retains legacy packing (check for a single group before
  dispatch). The first ID names each group; `headings`, `merged_ids`, line ranges
  and complete source bytes remain available. Verify each heading's coverage,
  citations and local additions against worker notes and actual output at integration.
- Batch independent setup reads. Dispatch by ID, paths, local ranges and decisions;
  avoid copying guides, source bodies and raw reports into prompts. Read one full
  lossless view per input per role; use the reader for long lines, check any
  truncation, reopen originals for ambiguities, changes and required re-review.
- Targeted fix → same section worker/session, changed inputs plus affected context.
  Accepted unrelated sections retained. No new whole-article generation.
- Fidelity review → complete source/draft section pair, relevant terms/context,
  exception-only `FIX` / `LOG` findings or `PASS`. Repair material defects;
  retain nonblocking findings without delaying publication. Follow
  [terminology consistency doctrine §6](terminology-consistency.md#6-review-every-section-gate-only-on-material-defects).
  Full assembled review, exact preview and save guards unchanged.
- Turn-reducing commands: `lookup-batch` (per-word evidence files, one turn),
  `offline-audit` (deterministic checks in one turn, separate reports), and
  `evidence-pin`/`evidence-verify` (replace ad-hoc pin/verify scripts). Same
  evidence, checks and guards; only the turn count drops. Batch ≤50 words;
  pending 502 evidence retained, resumed later per policy, never polled.

## Reusable local commands

### Reuse reviewed terminology and audit results

For new local articles, batch distinct source spellings by domain/language before
dispatch. Save a JSON array of strings and query once per batch:

```bash
python3 -m mgwiki_editor knowledge-index --terms runs/JOB/terms.json --language en --domain medicine
```

Exact case and accents matter. Send workers only relevant senses and pinned local
evidence. Review conflicts, ambiguous senses and missing terms; do not choose by
frequency. Shared candidates are advisory. Verify current meaning and preserve
all required technical, Kajy and dictionary checks. Reuse an already pinned lookup
within a job only when its edition, term and evidence still apply.

For `lookup-batch`, supply `--reuse-index evidence/dictionary.json` pointing to
job-relative `dictionary-index` output. The batch verifies the index against
current files and reuses a single dated `found` response with entries, citing
the original path. Conflicts, misses and pending replies stay on the normal
lookup path. An all-hit batch creates no new reply directory. Omit the option
for fresh lookups.

For `knowledge-index --terms TERMS --language en --domain medicine`, optional
`--database PATH.sqlite` builds or reads an immutable SQLite snapshot of reviewed
general tips and examples. Use a fresh path after shared entries change. Optional
`example` on a reviewed entry has keys `source` and `translation` (one short,
reusable bilingual example, never an article draft). Separate `suggestions` show
exact or nearby problem/example matches; `matches` remains exact terminology.
Read relevant suggestions only; confirm context and evidence independently.

See [translation units](translation-units.md) for single-reader assignments,
delta checks and repair. Keep full guides once per worker session. On resume,
send IDs and evidence paths instead of replaying guides, source and reports.
Assembly adds ranges and structural counts to section handoffs automatically;
workers still record coverage by heading, decisions, exceptions and open issues.

`session-usage --input sessions.json --translated-words N --published-articles M`
normalizes selected counters using supplied scope totals. Optional string labels
`article`, `agent`, `model`, `phase` survive per session. Reported costs require
numeric `cost` on every selected session in the same currency. Retry cost counts
only separately labeled `phase: retry` sessions when all phases are supplied;
mixed-session repairs need separate measurements. Compare like scopes only.

After reviewing reusable senses, use `vocabulary-view` record indices and full
file SHA-256. Add `vocabulary_indices` (distinct zero-based integers) and
`reviewed_vocabulary_sha256` to a reviewed general `translation-memory.json`
entry with matching domain and source language, target `mg`. Use a fresh ID.
Run normal `knowledge-promote`; it stores only term, sense, expression, original
status and index for those records. Select verified/descriptive records with
job-local evidence only. No mass import of past jobs. Empty store means no hits.

```bash
python3 -m mgwiki_editor offline-audit --job runs/JOB --output runs/JOB/a1.json
python3 -m mgwiki_editor offline-audit --job runs/JOB --reuse a1.json SHA256 --output runs/JOB/a2.json
```

For follow-ups pass the previous successful manifest's printed hash and repeat
all required flags (including metadata `--evidence` and `--vocab-audit`). Reuse
only previously reviewed, unchanged reports. Every check depends on the draft;
source changes invalidate coverage and citations, evidence changes invalidate
metadata, vocabulary changes invalidate terminology. SQLite math checks always
run when requested. Tool changes invalidate reuse. Read new/changed reports and
any still-open findings. A successful check means execution completed, not that
findings were cleared. Retain full final editorial, raw and preview reviews.

### Primary base + secondary additions (opt-in)

For an authorized multi-source translation, choose one primary base. Read both
complete pinned sources, compare overlapping claims once, assign distinct
secondary facts/qualifications/sources to relevant sections. No automatic
semantic deduplication or shortened article. Existing Malagasy/sandbox material
still needs full preservation/merge review.

```bash
python3 -m mgwiki_editor sources-plan --job runs/JOB --secondary source-fr.wiki --output runs/JOB/alignment-v1
python3 -m mgwiki_editor sections-plan --job runs/JOB
```

`sources-plan`: new `alignment.json`, `primary-reader.jsonl`,
`secondary-reader.jsonl`. `--primary` defaults to job-relative `source.wiki`;
`--secondary` also job-relative. Inventories cover every section, including lead
and appendices, with inclusive line ranges, byte sizes and exact hashes. Equal
headings/text supply comparison hints only. Every secondary section starts
`action: unreviewed`; coordinator records explicit additions, overlap decisions,
conflicts and reasons in a separate editorial record. Generated alignment is not
an accepted merge plan, section dispatch, review attestation or omission authority.
Cross-language heading alignment remains editorial. No sources fetched here.

### Lossless source readers

New local `sections-plan` assignments automatically include `source-reader.jsonl` beside
unchanged `source.wiki`; each plan row records its reader path/hash. Assembly
recomputes readers from source and rejects altered views, even with edited hashes.
Legacy plans without readers still work; no migration or old-job mutation.
Configured broker retains its existing plan/worker contract and raw source inputs;
this rollout does not add reader or packet operations to broker capabilities.

Readers contain JSONL records `{ "line": N, "offset": N, "text": "..." }`.
New section readers mark `pack_lines: true` in the plan: adjacent short lines
share one record. `line` and `offset` identify the first character in the
fragment for that record. Older readers retain their original layout and hashes.
Read every record. Decode JSON and concatenate `text` values in order, with no
separators, to reconstruct exact source UTF-8, including CRLF, trailing whitespace
and absent final newline. Offsets count Unicode characters, not bytes. Escaped
text chunks default to 600 characters (80–1200 via packet/source-plan
`--chunk-chars`); record labels add overhead. These are complete views, not
summaries or article wikitext. Retain raw sources for citation/context review.

### Automatic citation protection

New local CLI `sections-plan` runs protect eligible bibliography templates by
default. Dispatch each row's `citation_reader.path` (`worker-reader.jsonl`)
when present, otherwise `reader.path`. Both are packed JSONL. The coordinator
reads the full original; workers use the complete assigned view plus relevant raw
evidence. Preserve each marker exactly once in order, attached to its claim and
reference. Translate surrounding prose and notes. Short citations, positional
parameters, nested refs and detected quote/note fields stay visible.

`sections-assemble` regenerates masked inputs from pinned source, verifies the
reader and marker inventory, checks order and ref name/group, then restores exact
template bytes before link and optional native citation conversion. Inspect
`assembly.json` → `citation_restorations` for section and citation hashes. Review
claim alignment, local template support, archive-copy removal and final output;
marker checks cannot establish meaning. Fix marker errors in the same worker
session. For intentional citation edits/reordering plan a fresh local job with
`sections-plan --no-mask-citations`. Broker and legacy plans use raw inputs.

### Manual citation packets (opt-in; use separately from automatic protection)

Coordinator creates packet before dispatch; worker receives assigned section
context, relevant terminology and complete reader. Never replace a whole article
with one packet/worker assignment.

```bash
python3 -m mgwiki_editor section-pack --job runs/JOB --source sections/00-lead/source.wiki --output runs/JOB/packets/00-lead-v1
python3 -m mgwiki_editor section-restore --job runs/JOB --packet packets/00-lead-v1/packet.json --translated sections/00-lead/section.wiki --output runs/JOB/restored/00-lead-v1
```

Pack writes `worker.wiki`, `reader.jsonl`, `packet.json`. Masking protects only
recognized, identifiable bibliography templates. Exact template bytes, including
archive URLs/dates, custom fields and names, stay in manifest. Outer ref tags,
names/groups, reuse calls, explanatory notes, quotations, IPA and filenames stay
visible; quoted citation templates, literal tags and unfamiliar markup are not
masked. Unsupported citation forms remain visible: this is not a universal
reference extractor. Original section sources stay unchanged. Workers preserve
every reserved `⟦MGWIKI-CITE-...⟧` marker exactly once and translate prose, not
markers. Metadata remains available for focused evidence review without repeated
model regeneration.

Restore recomputes packet from original source, checks manifest equality and
requires exact marker inventory; missing, duplicate, malformed or unknown markers
fail before output. It writes new `section.wiki` + `restoration.json` candidate
only. Does not overwrite worker output, root draft, vocabulary or review gates.
Intentional source/citation changes require fresh packet and explicit review,
never editing registry values to bypass a failure. Preserve masked output and
restoration provenance before coordinator adoption of a reviewed candidate into
normal section assembly. Include relevant packet/source/restoration paths in
existing evidence records when adopting; manifests are not transitive evidence
or review authority by themselves.

Article lint rejects unresolved reserved markers, including inside literal/math
markup. Restoration does not prove marker-to-claim alignment, reference graph
correctness, source support or Malagasy template availability. Existing citation
conversion, local-link/number/coverage checks, vocabulary, full raw/rendered
editorial review and guarded preparation/publication remain mandatory. These
commands refuse prepared/save-attempt jobs, existing output directories, unsafe
paths and symlink output parents; configured broker fails closed for these new
commands, with no direct-IO fallback.

### Existing check/evidence tools

Prefer sections-plan, sections-assemble, coverage, dictionary-index,
vocabulary-report, citation-audit, metadata-audit, vocab-audit,
transcription-audit, terminology-audit, knowledge-index, native-summary,
native-search, vocabulary-merge. Custom script only
for missing functionality, not a new per-job copy of existing operations.
Batch independent offline checks in one shell invocation when useful; remote
Wikipedia/dictionary operations remain serial per coordinator through shared gate.
No shell sleep/poll loops or parallel remote requests within one article. Sibling
coordinators share FIFO request admission, not a whole-command/global job lock.

Supported report/read/lookup commands accept `--output NEW_PATH --summary`:

```bash
python3 -m mgwiki_editor vocabulary-report --job runs/JOB --vocabulary vocabulary.json --output runs/JOB/evidence/vocabulary-report-v1.json --summary
python3 -m mgwiki_editor coverage --job runs/JOB --draft runs/JOB/draft.wiki --output runs/JOB/evidence/coverage-v1.json --summary
```

Full JSON saved exclusively. Stdout: path, exact hash/bytes, counts, scalar signals.
Error exits unchanged; summary is not a successful editorial review or permission
to omit failures. Inspect relevant full report details before decisions. Preview,
source/local snapshots and final raw article still read completely. Reuse only
actual hash-bound unchanged checks; changes invalidate affected evidence and
require fresh preparation. Every live revision/account/save/readback guard stays.

## Bounded evidence slices

Large job evidence (media reviews, dictionary batches, vocabulary memos) must not
enter model context whole. Page it:

```bash
python3 -m mgwiki_editor json-slice --job runs/JOB --path evidence/media-editorial-review-v01.json \
  --key files --offset 0 --limit 20 --field filename --field decision --field reason
```

Job-relative JSON file only; `--key` addresses one exact array path (omit for a
root array). `--offset/--limit` page it (limit 1-100); `--field` repeats to keep
only named fields. Output pins the source path, SHA-256 and byte size, reports
`total_items`/`next_offset` and the omitted field names. The source file is never
modified, nothing is inferred, merged or completed, and the slice is not a review
or approval. Under a configured broker the command fails closed; no direct-IO
fallback. Use `vocabulary-view` for memo records and `vocabulary-pack` for a lean
candidate plus lossless auxiliary archive.

## Current vocabulary vs history

```bash
python3 -m mgwiki_editor vocabulary-view --job runs/JOB --limit 20
python3 -m mgwiki_editor vocabulary-view --job runs/JOB --section 00-lead --offset 20 --limit 20
```

Exact `--term`/`--section` filters; no substring, case, plural or sense merging.
Offsets index filtered matches; record_index always original memo ordinal.
Source hash, total/matching counts and next_offset expose incomplete paging.
Current definitions/wording/status exact; auxiliary fields/evidence paths omitted
and identified. View does not validate raw evidence, resolve terms or approve.
Add `--include-evidence` to list exact direct evidence paths/archive pointers for
selected records without replaying historical check objects; read relevant files.

New entries: one current sense/choice/definition/status record; raw lookups and
coordinator checks/history stored once in evidence. Keep relevant raw dependencies
directly in evidence_files. Do not append job-wide history/review objects to every
entry. Existing editorial-state.json review_evidence can bind shared reviews once
with exact hashes; never fabricate review attestations.

Optional large-memo candidate:

```bash
python3 -m mgwiki_editor vocabulary-pack --job runs/JOB --vocabulary assembly/worker-vocabulary.json --output runs/JOB/vocabulary-candidate-v1
```

Creates new vocabulary.json + details.json; source/root artifacts unchanged.
Current decision fields stay inline. Auxiliary JSON values content-addressed once
in archive, with per-record field mappings. Every original direct evidence path
retained; archive path added to each record, so existing proposal hashing binds
archive AND raw dependencies. No new implicit/transitive manifest format.
No status upgrade or semantic deduplication. Archive source hash retains lineage.
Coordinator reviews relevant archived fields before adopting; apply the vocabulary
blocker threshold in `docs/editorial-fallbacks.md`. Do not
blindly adopt a compact view as a review. Exact archive values + current records
allow original-record reconstruction (remove packed_details/archive evidence
suffix, restore mapped fields). Raw source file itself remains unchanged.
Prepared/save-attempt jobs and already-packed input refused. No automatic adoption,
rebase or review gate writes. Keep archive after adoption; deleting it blocks
preparation. Configured broker supports existing --summary reporting; new view,
pack and usage commands currently fail closed there, never fall back to direct IO.

## Offline usage measurement

```bash
python3 -m mgwiki_editor session-usage --input SESSION_COUNTER_SNAPSHOT.json --output runs/BATCH/usage-before.json
```

Input: saved OpenCode session list or API `{ "data": [...] }` response. No live
server/statistics request. Default sums unique roots only; repeat `--session ID`
for exact selection. Parent+child aggregates rejected; counter aggregation
semantics not assumed. Input, cache read/write, output, reasoning separate;
reasoning not added to output. No invoice/provider price inferred. Retain scope,
model, article/job IDs and before/after snapshots for meaningful comparison.

Measure per accepted article: input/cache/output/reasoning, calls/repair passes,
memo bytes, elapsed time, provider charges when available. Use representative
ordinary/math/medical articles for later authorized trials; no wiki writes during
harness development. Budget exhaustion → retained incomplete/deferred work, never
skipped sections/review/save checks. No unmeasured savings claims.

Packet reports include source/worker byte sizes and protected-citation counts;
byte reduction is not token savings. First trial: one medium article, same model,
same required coverage/review, record complete coordinator + worker scope without
double-counting aggregates. Compare all input/cache/output/reasoning counters and
repair passes, including alignment/packet/review overhead. Accept only with no new
meaning loss, missing sources or weaker review. No live trial authorized by
implementing/testing this tooling.

## Disk-first sessions and compaction

Conversation is scratch state; artifacts are the record. Coordinators write
handoffs, notes, review evidence, receipts and blockers to disk as they go, then
let compaction trim the transcript between stages — after each accepted section
batch and before whole-article review. After compaction, re-read the required
pinned artifacts (snapshots, section files, handoffs, review evidence, final raw
draft/preview) instead of trusting summarized conversation. A compacted summary is
never review evidence, an editorial attestation or a save receipt. Do not compact
across an uncertain save; reconcile the receipt first. Compaction is harness-driven,
so the instruction is not a guarantee: if the session compacts while a save receipt
is unconfirmed, stop article work, reconcile the destination and the local receipt
through the paced gateway, and only then continue. If a worker session compacts,
it re-reads its assignment and pinned inputs before writing; it must never
continue from a summary alone. V2 exposes `compaction.auto`, `compaction.keep.tokens`,
`compaction.buffer` and `experimental.background_compaction`; none are set here, so
the harness default applies and no runtime compaction has been recorded. Changing
them is a deliberate policy decision, not a token shortcut.

## Model/reasoning pilot (opt-in, no default change)

All roles currently run gpt-6.1-sol/high. Optional pilot: routine section drafting
on a lower reasoning variant; high reasoning stays mandatory for coordinator review
gates, medical/legal/living-person content, naming/identity decisions and final
assembly. Run per session via the TUI/model selector or an explicit temporary
config override; do not change project defaults or agent files for the pilot.
Trial design: pick one ordinary + one math article already covered by the current
workflow baseline; run session-usage before/after; compare draft SHA-level
coverage, vocabulary statuses, citation/link inventories and review-gate outcomes.
Accept only when the coordinator's full editorial review finds no new unresolved
meaning, coverage loss or citation damage. Quality regressions end the pilot.
