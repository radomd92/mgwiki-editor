# Budgeted Malagasy articles

`budgeted-mgwiki-editor` and assigned `mgwiki-article` coordinators follow the
editor's standard skills, terminology, evidence, recovery and sandbox-only
rules. The user's budget defines a **partial source scope**. Use the incremental
steps below instead of the full-source plan and full-article regeneration.
Preserve draft-only limits. Each article has its own job and limits.

## Measure before editing

Resolve the exact source topic and same-topic Malagasy title first. Preserve the
user request in notes. Pass every specified nonnegative integer to guarded
`python3 -m mgwiki_editor init` with the usual source, title and job arguments.
Require at least one size parameter; ambiguous input or no budget → report the
missing constraint. Never retry without the flags. Use the same limits on an
authorized rebase and report the changed baseline. Explicit broker routing
currently rejects this mode; no fallback.

| Parameter | CLI | Meaning |
|---|---|---|
| `max_size_increase` | `--max-size-increase 1000` | Hard: original size + 1,000 |
| `max_total_size` | `--max-total-size 30000` | Hard: 30,000 total |
| `min_total_size` | `--min-total-size 10000` | Desired lower bound |
| `target_total_size` | `--target-total-size 12000` | Preferred stopping point |

Underscore flags also work. Legacy `--max-growth` and `--max-chars` remain
aliases. Both maxima → smaller ceiling. The baseline is the pinned Malagasy
mainspace revision, zero for a verified missing page. A prior sandbox is
preserved and merged; its size does not change the baseline. Initial and
final measurements call `sample_score.article_size` with the progress report's
pinned interwiki languages and Malagasy weight 1.0, including its comment
and interwiki deductions. Never estimate from bytes, raw length or tokens.

`init` returns `budget`; `python3 -m mgwiki_editor budget-check --job runs/JOB`
remeasures offline. `fits: false` (exit 1) blocks publication. Other errors
require investigation. Read `stop_expansion`, `remaining`, `target_remaining`
and `conflicts` before requesting more work. If the existing article already
meets the target, return a no-change report without rewriting or saving.
Stop adding content once the target or hard ceiling is reached. If only a
minimum is given, stop when met. A target below the minimum or a preference
above a ceiling must be reported; respect the target stop and both hard limits.
Finish necessary citation, merge and validation work before handoff.

## Retrieve and patch incrementally

1. Read existing and sandbox snapshots and the pinned lead (`source.wiki`).
   `budget-check --job runs/JOB --outline` shows local structure. Reuse
   validated terminology and prior reviewed evidence for unchanged material.
   Preserve accurate relevant facts, useful links, categories, existing
   citations and local phrasing. Compare meanings before proposing additions.
2. Before assigning the lead, follow **Infobox selection** in `docs/edition-protocol.md`
   even for a manual table or absent hint. Check `Endrika:Infobox firenena` directly
   for countries including Singaporo. Prefer verified local templates, count their
   fields in the budget and document any fallback in `notes.wiki`.
   Fill missing lead information first. Translate the complete lead when
   possible, counting already present equivalent information as covered.
   If a measured complete lead exceeds a hard limit, retain essential missing
   facts, context and citations in fluent Malagasy. Record the full candidate's
   measured excess, omissions and reason. Never truncate a sentence.
3. Only when needed, run `python3 -m mgwiki_editor budget-section --job runs/JOB
   --outline` for the pinned revision's heading index. Select introductions
   and essential facts in level order (`==`, `===`, progressively deeper),
   preserving ancestors and reading order. Prefer substantive well-sourced
   material over lists, examples, detail and repetition. Add secondary material
   only after higher priorities. No empty headings or orphan subsections.
4. Fetch individual sections via `budget-section --job runs/JOB --index N`.
   Reads are cached. MediaWiki may include nested subsections; reuse those
   local ranges and send only needed passages to workers. `--dependency` is
   reserved for indispensable evidence such as a named reference definition
   after a target stop. Never use it to expand further.
5. Assign each selected passage to `mgwiki-section` with source path/lines,
   relevant local context, vocabulary, citation dependencies and exclusive
   `runs/JOB/sections/ID/` output. For citation masking use `section-pack`
   and `section-restore` on selected complete passages. Preserve exact markers
   and review restored metadata. Keep pinned originals and a map of source
   revision, section, ranges, facts and citations in `notes.wiki`. Apply
   accepted fragments as localized patches to `draft.wiki`. Do not regenerate
   untouched sections. Reuse workers for targeted corrections. Measure after
   each integration before dispatching more. Stop at a coherent boundary near
   target; avoid gratuitous overshoot. No padding or invented references.

## Validate and report

Use `budget-check --job runs/JOB --changes` for changed introductions,
added/removed links and references, duplicate-line candidates and new empty
headings. Inspect new targets for same-topic meaning and valid anchors. Review
each new fact against its source and preserve all associated citations,
qualifiers, locators, shared definitions and bibliography dependencies. Check
losses against **both** local snapshots. Resolve duplicate meaning even if
wording differs. The tool detects structural candidates; semantic decisions
require editorial review. Keep citations with their claims, including when
relocating definitions. Drop optional additions as whole units if needed.

Use all normal final audits, style and raw/rendered checks. `source.wiki`
contains only the lead: supplement lead coverage with the selected section
inventory and evidence for each patch. Reuse unchanged hash-bound checks
where supported. Record evidence for `lead_coverage`, `section_priority`,
`retained_claim_citations`, `no_duplicates` and ordinary `review.json` gates.
Set true only after review. Also record in `review.json`:

- `translated_sections`: list of actual section names or `lead`;
- `lead_status`: `complete`, `already_covered` or `partial`;
- `quality_conflicts`: list of explanations for partial lead, conflicting
  limits or missed preferences. Empty list if none.

If accurate local material and a meaningful cited expansion cannot fit,
retain work and report the conflict without publishing. Soft goals alone
never justify removing citations, padding or sacrificing clarity. Finalize
whitespace before review. Prepare and publish recheck hard limits. Preserve
all proposal, live revision, preview, receipt and uncertain-save guards.

Return a JSON object per article from `budget-check --job runs/JOB`, including
`original_size`, `final_size`, `character_increase`, `translated_sections`,
`lead_status`, `effective_cap`, `fits`, `compliance`, `conflicts`,
`quality_conflicts` and `token_consumption`. For attributable session counters
pass `--usage PATH` with a job-specific session list in `session-usage` input
format. Otherwise return `null`; never estimate or double-count. Add disposition
(`no_change`, `draft_only`, `blocked`, `unconfirmed` or `confirmed`), receipt
URL/revision when confirmed, and issue paths. Distinguish candidate size from
live size on blocked or unconfirmed work. For a no-change decision use
`budget-check --job runs/JOB --no-change` to report the actual baseline as
final. Never label partial coverage a full translation.
