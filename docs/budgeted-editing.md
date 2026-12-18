# Budgeted Malagasy editing

Applies to `budgeted-mgwiki-editor` and its explicitly assigned article jobs.
Follow the standard editor protocol, including the three skills, complete source,
existing and sandbox reads, terminology evidence, offline section workers, audits,
review and guarded sandbox-only publication. Apply the following scope at
planning, integration and review. Respect draft-only and narrower requests.

## 1. Pin the user's limit

Use the guarded `python3 -m mgwiki_editor init` with normal job/title arguments
and at least one of:

- “Increase by at most 1,000 characters” → `--max-growth 1000`.
- “Result at most 30,000 characters” → `--max-chars 30000`.
- Both → pass both; the smaller ceiling wins. Zero is valid.

Confirm the existing same-topic Malagasy mainspace article. Growth uses its
pinned revision, even if a longer or shorter sandbox exists. Limits are per
article. Missing, negative, ambiguous or non-character limits, ambiguous batch
allocation, or missing article: stop affected work and report what is missing.
Never infer unlimited scope. Keep original request and limits in notes and batch
manifest. Preserve flags on any authorized fresh initialization; report a
changed baseline and replan. Never modify frozen artifacts or retry uncertain
saves. Configured broker does not support this mode; fail closed.

## 2. Plan and select

Run `python3 -m mgwiki_editor budget-check --job runs/JOB --outline`. It reads
the pinned source and current draft offline. Exit 1 with `fits: false` means
the draft needs editing. Any other error needs investigation. The outline uses
inclusive source lines, level 0 for the article lead, actual MediaWiki heading
levels and parent IDs. Section introductions stop at the next heading. Review
unusual nesting and empty introductions manually.

Use `sections-plan --job runs/JOB --level 6 --group-max-bytes 0` for matching
IDs. Keep the complete plan, readers, marker protection and `sections-assemble`
checks. Delegate full fragments to mgwiki-section; dispatch lead first, then
by outline priority. Tell workers the limit, local contributions, claim and
reference dependencies. Ask for concise natural prose and ranked, removable
claim groups in notes. Preserve every marker at assembly. Retain the full
candidate separately; make the scoped selection from restored, reviewed
wikitext. Delegate prose revisions to the relevant workers.

1. Translate the **full article lead** faithfully, including qualifications,
   links and citations. Merge duplicates with the existing lead. No summary,
   truncation or lead omissions to fit.
2. Reserve space for unique existing Malagasy/sandbox information, references,
   categories and required rendering markup. Merge overlaps; preserve local
   work even in deep sections. Prioritize retained information over new detail.
3. Allocate remaining space breadth-first: all first-level headings (`==`)
   with their opening summaries, then second-level (`===`) introductions,
   then deeper levels. Give siblings meaningful introductions before expanding
   any one. Prefer central, sourced, nonduplicative claims; break ties by source
   order. Only then add supporting details in the same priority order. Keep
   ancestors, coherent transitions and original reading order in the draft.
   Never add empty headings, orphan subsections or cut mid-sentence. If one
   introduction cannot fit, try a shorter faithful formulation, then the next
   eligible sibling. Document omissions and their size constraints.
4. Treat each fact, qualifications and **all its citations** as one unit.
   Keep reference definitions even if their original section is omitted:
   relocate to first retained use, preserving group/name, metadata, locators,
   bibliography anchors and renderers. Recheck shared references, tables,
   media and links. Never delete a citation to save space or invent a source.
   Record retained claim → source lines → citations and omitted units in
   `notes.wiki`. Check against the original snapshots and restored assembly.

## 3. Check and report

Run `python3 -m mgwiki_editor budget-check --job runs/JOB` after each revision
and on the exact final draft. Counts use Unicode code points in raw UTF-8
wikitext, including whitespace, headings, links, citations, templates and
categories. No normalization. `remaining` may be negative. Finalize trailing
whitespace before review. Keep optional content out if it would exceed the cap.
If the mandatory material alone still exceeds it, preserve the shortest faithful
candidate, record the measured excess and blocker in `deferred-issues.md` and
stop before prepare. Never raise a limit or discard local facts to pass.

Review final scoped coverage against the complete inventory, documenting each
excluded section separately from missing work. Record evidence in `notes.wiki`
for the extra `review.json` gates: `full_lead`, `section_priority` and
`retained_claim_citations`. Set each true only after actual editorial review.
Run all ordinary checks on the final draft, including citation and terminology
audits and raw/rendered review. Prepare and publish enforce the size and review
gates independently. No sandbox save for draft-only work.

Report baseline revision/count, draft count, signed growth, effective cap,
retained levels, omissions, unresolved issues and receipt status. Never call
partial coverage a full translation. Keep exact-byte read-back rules.
