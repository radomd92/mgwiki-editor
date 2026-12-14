# Draft publication readiness

Entry: select `mgwiki-publisher` or invoke `/mgpublish`.
Scope: newest **250 Bot-Jagwar contributions**, all namespaces first; then exact
`Mpikambana:Bot-Jagwar/<title>` candidates, deduplicated newest-first.
No service installation, scheduler or background daemon implied.

**Mainspace publication/page moves forbidden by this role's authority and save guards.**
Current agent reviews only; passing quality never grants authority. No remote
writes, no sandbox resave, no mainspace copy/move workaround. Harness development
and tests perform no live article operations. Existing mgwiki-editor sandbox save
path unchanged. Mainspace promotion is NOT implemented.

`AGENTS.md` defines shared safeguards and role scope. Editor-only workflow lives in
`docs/mgwiki-editor-policy.md`; it is not a blanket authority policy for unrelated
agents. This publisher's own read-only contract remains independent and unchanged;
different agent selection or a policy-scoping edit cannot grant a write path.

## Discovery

```sh
python3 -m mgwiki_editor publication-candidates --output runs/review-001/candidates.json --summary
python3 -m mgwiki_editor json-slice --job runs/review-001 --path candidates.json --key candidates --offset 0 --limit 20
```

Fixed mgwiki/account; no caller-supplied user, host, namespace filter or write
target. Pagination serial through `Wiki`/shared transport, total ≤250 contributions.
Duplicate edits collapse only after scanning; mainspace/other-user/root-user pages
excluded. Suppressed entries recorded, not inspected. Malformed/warning/error/
non-progressing responses fail closed; no partial queue called complete.
Fewer than 250 permitted only when API history exhausted. Original parsed response
pages + canonical response digest retained. Digest = provenance, not authentication.
`latest_bot_revision_id` = discovery hint, never current sandbox revision.

Output exclusive; existing evidence never replaced. Discovery marks every candidate
review_required; does not fetch article bodies, set gates or approve anything.
`mainspace_publication_allowed` always false. Explicit broker settings: command
currently unsupported, fails closed; never unset settings or use direct fallback.
Ordinary CLI needs no optional broker. Existing pacing/cooldowns/auth unchanged.

## Single-article review contract

Queue delegates fresh mgwiki-article per candidate; **review-only/no-save**.
Coordinator reads mgwiki-style, mgwiki-edition, mg-vocab, full local style guides
and normal edition/recovery protocol. No new translation/edit authorization.
Keep historical jobs immutable; exclusive `runs/<queue>/reviews/<id>/` for findings.
No repair during readiness review. Later authorized fixes use mgwiki-section;
never whole-article generation or direct coordinator prose substitution.

1. Match exact sandbox destination against local job metadata. Verify source
   language/title/revision, pinned source/existing/sandbox bytes, vocabulary/media/
   link evidence and prior receipt lineage. Existing receipt proves only historical
   sandbox save, never current quality or mainspace publication. Missing source
   identity/evidence → blocked_evidence; never infer source from title suffix alone.
2. Fetch current sandbox through guarded `read --lang mg --sandbox`; no redirects.
   Pin complete current text/revision/hash, plus source and current Malagasy
   mainspace snapshots via normal CLI. Record explicit handling for missing pages.
   Distinguish old pinned source from current source; changed revisions invalidate
   stale attestations. Preserve historical evidence; no resetting uncertain jobs.
3. Review exact CURRENT sandbox text, not old local draft.wiki. Initialize fresh
   review job with verified source/title inputs when needed for existing audits;
   normal `init` pins current source/existing/sandbox and makes draft.wiki from
   sandbox. Retain complete historical source context too. Missing/redirected
   sandbox → blocked_evidence, never audit mainspace fallback as if draft existed.
4. Read complete source/existing/sandbox/current draft; compare every section,
   infobox/table/gallery, image/caption/alt text, references, links and appendices.
   No silent omissions. Record source-to-draft mappings/justified omissions.
5. Run existing local checks on exact reviewed bytes: validate, coverage,
   citation-audit, metadata-audit, vocabulary-report, terminology-audit,
   transcription-audit, applicable vocab-audit. Read findings, not just exits/counts.
   `offline-audit` may bundle reports, never replaces editorial review. Pin report
   paths/hashes. Missing required evidence/check stays incomplete, not passed.
6. Review all gates below with concrete evidence. No score threshold, article-length
   cutoff, citation-count shortcut, auto-all-true, or reuse of stale review.json.
   Inspect offline preview under normal edition protocol; network rendering only
   through guarded Wiki/authorized broker operations, never external resources.
   Do not call prepare/publish merely to obtain rendering. No image/URL fetch.
7. Re-read live sandbox/source/existing revisions through paced gateway after
   review. Changed page → invalidate readiness, retain findings, re-review changed
   evidence; never silently bless stale text. Result describes reviewed snapshot,
   not permanent readiness or future revision authority.

## Quality criteria — all required

Use exact `mgwiki_editor.core.GATES` names; each needs pass/fail/blocked + rationale
and evidence paths/hashes. An audit candidate can be legitimate; document reviewed
disposition rather than blindly suppressing it.

| Gate | Required evidence |
| --- | --- |
| meaning | Faithful source sense; no invented facts; uncertainty/attribution retained; sensitive medical/legal/living-person claims safe |
| fluency | Natural encyclopedic Malagasy; grammar, apostrophe spacing, names/transcriptions and local style reviewed throughout |
| coverage | All scoped sections/local contributions, tables, media and appendices reconciled; omissions justified |
| terminology | Vocabulary senses/definitions/evidence reviewed; block only if no usable term exists and supported transcription fails; domain acronyms, French-first medical terms, Kajy/country evidence where applicable |
| citations | Inherited citations accepted as reliable and preserved; named/grouped refs resolve; attribution/license/copyright requirements met; no external-access claims or archive-copy links (archive.org or any archive.* alias) in article output |
| links_templates | Same-topic existing targets or faithful translated red links per docs/editorial-fallbacks.md; labels/anchors; Jereo koa links; local hatnotes/templates/infobox fallback; file availability/license and captions checked |
| neutrality | Encyclopedic tone, due weight and source-attributed claims; no invented contradiction resolution |
| existing_preserved | Current Malagasy article and sandbox contributions deliberately reconciled; no blind overwrite or merge-identity ambiguity |
| wikitext_only | Raw MediaWiki valid; live local categories preserved; complete raw text + offline preview reviewed |

Source contradictions alone nonblocking: source-issues.md stable IDs, exact claims/
citations/revisions, handling and next action. Separate deferred-issues.md for
material meaning, evidence, unsafe content, merge, technical/service blockers.
Retain histories; link both paths from notes.wiki and report. No article TODOs.

## Result / queue contract

Coordinator writes `publication-review.json`, schema 1, at assigned review path:

- candidate ID, exact sandbox title, source-job/evidence lineage;
- reviewed source/existing/sandbox snapshot paths, revision IDs, SHA256 values;
- `gates`: every required gate, status + rationale + exact evidence references;
- complete audit/preview paths/hashes, reviewed sections/media/link mappings;
- final live revision recheck evidence; source/deferred issue paths;
- `quality_status`: review_required / changes_required / blocked_evidence /
  deferred_service / quality_ready;
- `publication_status`: publication_blocked_policy;
- `mainspace_publication_allowed`: false; `remote_write_attempted`: false.

quality_ready requires every gate passed, full preview/raw review, complete scope
and unchanged final live snapshots. Explicit N/A findings need rationale, not omitted
gates. Unresolved source disagreement alone does not change passing gate status.
Report booleans are attestations, not technical proof; queue verifies evidence and
never fabricates ready status. Missing/failed child → incomplete; resume same child.

Queue stores result paths/hashes, counts, child sessions and blockers, not article
bodies. No source/job evidence → retain blocked candidate; continue others. No
candidate found → report zero, never claim 250 drafts reviewed. Interrupted run →
persist exact continuation state, no promised execution after session stops.
Final: counts + report/memory paths + mainspace policy blocker. Never published.
