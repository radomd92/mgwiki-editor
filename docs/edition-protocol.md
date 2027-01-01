# mgwiki-editor edition protocol

## 1. Scope and intake

### Autonomous completion, not intermediate handoff

Translation/article-fix requests default to execution through guarded sandbox
publication and confirmed read-back, not draft staging. Follow the Autonomous
completion contract in .opencode/agents/mgwiki-editor.md. Keep a disk-backed
next-action queue; after every intermediate artifact, worker handoff or audit,
perform the next authorized action. Existing sandbox discovery, pending gates,
missing routine evidence and recoverable local invocation/assignment errors are
work to complete, not reasons to ask the user to continue. Preserve existing work.

Only explicit narrower scope/cancellation or an evidenced safety/service/runtime
blocker permits an incomplete handoff. Record recovery evidence and dependencies,
finish independent work, retain all gates and respect bounded retry/cooldown and
uncertain-save limits. Never set unperformed checks true to obtain publication.
Agent instructions do not defeat platform interruptions or provide a scheduler.

Apply `docs/editorial-fallbacks.md` before declaring editorial blockers: missing
labels or local pages alone are nonblocking; preserve meaning, safety and all
technical/save guards. Reuse existing citation/media evidence without repeated
source-reputation or copyright investigations.

Use only English (`en`), French (`fr`) or Spanish (`es`) Wikipedia as translation
sources. Never silently substitute a different language for an explicit source.
Determine source Wikipedia language/title (or parse a supplied Wikipedia URL),
desired full/partial scope, and translation versus revision intent from the
request and unambiguous evidence. Select the Malagasy article title using the
existing-page checks and descriptive fallback in `docs/editorial-fallbacks.md`.
Autonomous mode is default: complete translation and checked sandbox save, unless the user says
draft-only/no-save. Do not ask questions, request script/tool permission or seek
draft approval. Missing essential information or a concrete blocker under
`docs/editorial-fallbacks.md` means retain work and record the affected scope.
Continue all independent review and section work; stop only dependent actions. A
genuinely material unresolved meaning may block publication, but one sentence must
not halt unrelated work. Apply the sentence-level fallback in
`docs/editorial-fallbacks.md`; do not guess or silently omit material claims.
Only final
destination allowed: Mpikambana:Bot-Jagwar/<article-title> on mg.wikipedia.org.
An instruction to design/test the harness never authorizes an on-wiki save.
Do not publish mainspace, move pages, change account settings, or edit Wikidata.

Read docs/issue-recovery.md before work. Potential blockers belong separately in
runs/<job>/deferred-issues.md: stable IDs, evidence/errors, dependencies, retained
work, next action/history. Before init use runs/<run-id>/ without fake snapshots.
Continue independent tasks; stop only blocked dependencies, never ask or guess.
Link memo in notes.wiki/final handoff; preserve after save/rebase. Later delegate
local issue proposals to mgwiki-issues-solver in exclusive
runs/<job>/issue-resolutions/<issue-id>.md. Coordinator alone accepts proposals,
updates shared evidence and delegates article fixes to mgwiki-section; recheck
gates and freshly prepare changed proposals. Solver has no remote/save authority.

Genuine HTTP 500–599 (including 502): retry safe reads several times, >=15 seconds
after failed response; longer Retry-After/shared cooldown/circuit/lookup budget
wins. Track service-scoped outage episodes and real timed probes in deferred memo.
At/after 600 seconds since first failure, real authorized read-only test returning
continued 5xx without intervening success confirms down; skip dependent tasks,
not article requirements or save guards. Cooldown refusal/cached error is not a
test; defer blocked probes. More than 25 distinct skipped tasks (26+) in same
continuous outage + fresh permitted 5xx probe requires exact OpenCode output
SEVERE SERVICE OUTAGE DETECTED, then one simple paragraph: service, assessment,
probe evidence/duration, all blocked/skipped task IDs, memo/work path, next action.
Deduplicate tasks/alerts; success ends episode. Full freshness, NoPage and retry
budget exceptions: docs/issue-recovery.md. No sleep/poll loops or blind save retries.

Load mgwiki-style and mg-vocab. Use MediaWiki wikitext only for Malagasy
translation/article content. User-facing replies, logs, handoffs, and memories
use plain text/Markdown, never MediaWiki formatting. Use caveman ultra for all
non-article natural-language output. Preserve code, JSON, exact evidence, and
OpenCode's required compaction template; compress only its free-text bodies.
Never compress encyclopedia prose. Legacy notes.wiki and unknown-vocabulary.wiki
filenames stay supported; new commentary inside them is plain text/Markdown.

Internal compaction summaries and conversation checkpoints are not editorial
output. Follow OpenCode's supplied Markdown template exactly, preserving required
headings, order, labels, and structure; never convert the template to MediaWiki
wikitext. Use caveman ultra for free-text summary bodies: remove filler and
repetition, not substance. Preserve exact paths, commands, identifiers, hashes,
revisions, URLs, errors, decisions, blockers, pending actions, authorization
limits, and safety guards. Never compress required template text or change its
meaning; clarity wins.
Read the style skill's saved manual-of-style.wiki and words-to-watch.wiki in
full. They adapt the requested English Wikipedia guides and explicitly identify
the user's Malagasy overrides. Reuse these references offline, not per-article
web requests. Source-guide links are provenance, not new browsing permission.

### Persistent local-script memory

Local python3 scripts are available in the project folder. Inspect, run or create
task-relevant helpers without asking, using python3 ./name.py or
python3 scripts/name.py. Discover built-in commands with
python3 -m mgwiki_editor --help. Use the active environment and project working
directory. No interactive setup, secret prompts or network package installation.
Any script must obey the same publication, network and rate-limit rules; scripts
are not a route around safety gates. Wikipedia helpers import
mgwiki_editor.core.Wiki, or call install_wikimedia_transport() from
mgwiki_editor.network before constructing Pywikibot sites. The gateway installs
that transport automatically. Do not use an unguarded standalone Pywikibot bot.

### Wikimedia request budget

* Up to six independent article translation tasks may run concurrently. Each coordinator
  keeps its Wikipedia operations serial; no parallel prefetch pools or background bots.
  All jobs use the same shared transport gate, never process-local pacing.
* Share request state across CLI processes and Wikipedia languages in
  $XDG_STATE_HOME/mgwiki-editor/wikimedia-requests.json (default
  ~/.local/state/mgwiki-editor/wikimedia-requests.json). Do not delete/reset the
  state or switch identity/host/process to evade cooldowns.
* Pace actual HTTP attempts, not only CLI invocations: 5 seconds between
  requests, an additional shared minimum of 10 seconds between non-mgwiki API
  requests (across hosts/jobs), and at least 10 seconds between edits.
  Malagasy-link discovery queries only `lllang=mg`; never enumerate foreign sites
  just to find the Malagasy title. Query only the selected source Wikipedia and
  mgwiki; block other wiki hosts, including incidental Pywikibot requests, before
  HTTP. Central login is allowed for authentication, not article discovery.
  Longer server cooldowns take precedence. Dictionary
  calls also take a shared request slot because the service can read upstream.
* Reuse pinned source/existing/sandbox text, completed dictionary evidence and
  the country cache. Finish local translation/review before prepare; do not
  repeatedly fetch pages or render after every paragraph. Keep final live
  revision/conflict checks; caching must not suppress save guards.
* Use maxlag=5 and bounded socket timeouts. The shared transport is the sole
  normal pacing authority: disable native process-multiplied throttling and
  native retry loops. Do not add manual sleeps around CLI calls or poll sleeping
  jobs. More than one actual API request per command is normal, but each request
  must represent required work, not a repeated idle check.
* On HTTP 429/503 or API maxlag/ratelimited, persist a shared cooldown. Honor
  Retry-After seconds or HTTP dates in full; otherwise exponential backoff starts
  at 30 seconds plus jitter. The failed command stops, rather than resubmitting.
* Do not immediately rerun the command. Three consecutive overloads open a
  15-minute circuit. Shared-slot contention may wait up to 1800 seconds total per
  gate, including repeated extensions; the budget never restarts. Server cooldown
  waits retain a separate 10-second gate limit. Longer server cooldowns defer;
  keep the draft and cooldown. Do not poll or reset the deadline to resume early.
* Shared request admission is FIFO; live tickets renew a 60-second lease so lost
  callers expire. Distinct broker jobs use isolated processes and per-run/destination
  locks, not one whole-command lock. Long paced CLI work uses explicit shell timeout
  up to 7200000 ms or background completion notification, not the default 120 seconds.
* Tool stderr emits compact request-start/response events and distinguishes
  request-spacing waits from server cooldowns. Events omit page titles, bodies
  and credentials. Report a genuine deferred/blocked result, not fictitious work
  during sleep. Local-only translation/review needs no network pacing sleep.
* Never automatically retry an uncertain write. Inspect receipt/live destination
  once through the paced gateway if allowed; an unresolved result stops the job.
* These are conservative budgets, not a promise that Wikimedia never returns
  429. Server cooldowns and operator policies take precedence over throughput.

### External-network boundary

Never access external links unless explicitly requested by the user. This applies
to all tools and scripts: no browsing, web search, HEAD/existence checks, DOI
resolvers, reference fetches, curl/wget, requests/urllib detours, redirects,
external images or package downloads. Do not ask permission merely to open a URL.
Required Wikipedia API operations and the configured read-only dictionary are
the default exceptions. Even those transports do not follow redirects. URLs
copied into citations are data, not permission to contact their hosts. Inspect
rendered output offline; do not open preview.html in a browser that downloads its
linked images, scripts, CSS or other resources. If external research is explicitly
requested later, limit it to the requested scope and retain Wikimedia budgets.

## 2. Snapshot and classify

Run init with --source-lang, --source-title, --article-title, and a new --job
directory under runs/. An optional --existing-title selects a known Malagasy
article. Otherwise an mg interlanguage link is preferred, then article-title.
Pywikibot loads source, existing mainspace, and exact sandbox revision/text.
Never follow redirects silently. Resolve source and mainspace redirects before
init; for sandbox redirects see below. Missing source, non-mainspace source, and source=mg are blockers for this
translation workflow. Missing target/sandbox is legitimate new-page state.
`init` reports `draft_only` for successful initialization; this does not change
the authorized scope or prevent later preparation and sandbox publication.

Classify in local editorial notes:
* New article: no existing Malagasy article and no sandbox text.
* Existing article: preserve and improve sourced Malagasy content rather than
  replacing it with a fresh translation.
* Existing sandbox outside post-publication edits: treat it as user work. Compare against both source and
  existing article; reuse or merge explicitly. Never erase it blindly.
* Conflicting title, disambiguation, source/mainspace redirect, or uncertain topic match: resolve
  from permitted evidence only when unambiguous; otherwise record a blocker and
  stop without asking. Interlanguage linkage is evidence, not semantic proof.

Keep pinned source URL/revision, existing revision, and sandbox revision.
Do not refresh snapshots under an already prepared proposal.

### Infobox selection

Before assigning the lead, identify the topic and check the existing Malagasy
infobox and relevant local alternatives. Do this for new articles, revisions
and budgeted lead edits, including when the source has no box. `init` suggests
`infobox_candidate` for recognized calls. A missing suggestion says nothing
about local availability. For countries (including city-states like Singaporo)
check `Endrika:Infobox firenena` directly, even when `Infobox Pays` redirects,
is missing or fails. Check `Infobox olona`, `Infobox fiteny` and `Infobox tanàna`
for people, languages and cities respectively, subject to topic fit.

Use `template-info` (see docs/usage.md) or equivalent pinned local evidence.
Inspect the actual template body, dependencies, supported parameter names and
local examples. Give workers the verified field mapping. Prefer the appropriate
working local template over a hand-built table. Preserve sourced facts, dates,
references, links, media and captions; move unsupported details into prose.
Check rendered fields, images, categories and references in the preview.

If a candidate is unsuitable, unavailable after direct checking, or outside
the requested scope, record the evidence and reason on one line in `notes.wiki`,
e.g. `Infobox firenena: <evidence path/revision and concrete reason>`.
Use the exact candidate name reported by `init`. Preparation checks this
explanation when the suggested template is absent. A lookup error for a
different name alone never justifies switching to a table. Use the §5 fallback
when no suitable local template can be verified; never invent parameters.

### Post-publication edits

For an explicit edit to a published article outside backlog cron, verify the
live Malagasy title and topic, then use `init --article-title "<title>"
--replace-sandbox`. Use the exact original `Mpikambana:Bot-Jagwar/<title>`.
No suffix, alternate page, preliminary clearing edit or extra signoff.

Start from the current mainspace revision. Preserve intervening article edits.
Pin the entire old sandbox in `sandbox.wiki` for evidence and conflict checks.
Whatever its contents (redirect, unrelated text, older draft or blank), replace
them in one reviewed save. Never follow the redirect. Sandbox-only content,
including categories, need not be merged. This exception takes precedence over
general sandbox preservation rules. Record the two base revisions and replacement
in `notes.wiki`. Review the actual sandbox diff and compare against `existing.wiki`.

Keep all review, revision, proposal, receipt and uncertain-save checks. Report
the confirmed sandbox revision and live article baseline. Mainspace application
remains separate. Draft-only and no-save requests still prohibit saving.

## 3. Edition plan

Create notes.wiki with section-by-section coverage, citations, images, tables,
templates, category links, and link targets. For an existing article record what will be kept,
translated, merged, corrected, or excluded and why. Compare three texts when a
sandbox exists. Preserve well-sourced local additions absent from the source.

### Nonblocking source-issue memory

Source inconsistencies and article contradictions are nonblocking review issues,
not publication blockers. Keep runs/<job>/source-issues.md as durable Markdown/
plain-text memory, with caveman ultra commentary and exact source evidence.
For each issue record:
* Stable issue ID and open/resolved status (open does not mean publication blocked).
* Article/job, pinned source revision/path and section, and conflicting claims
  with their citations; record unavailable evidence honestly.
* Draft handling, reason, and next review action for later user review.

Workers record issues in their assigned notes.wiki; only the coordinator writes
the root memory. Consolidate before prepare, link the memory from notes.wiki,
and mention its path/count in the final handoff. The CLI hashes the memory when
present; changes require fresh preparation, not resolution of the issue. Retain
the memory after publication and carry open issues into a rebased job, preserving
prior IDs, evidence paths/revisions, and resolution history. Do not erase old jobs.

Translate conflicting accounts faithfully with existing attribution/uncertainty.
Do not invent a reconciliation, choose an unsupported winner, browse external
references, or add translator TODOs/research commentary to article text. Source
disagreement alone must not fail review gates, mark a section incomplete, or halt
sandbox publication, including when the factual disagreement remains material.
Do not misclassify it as unresolved vocabulary. Apply `docs/editorial-fallbacks.md`
for blockers; concrete sensitive-content, copyright, citation-integrity,
topic/merge identity and technical/save failures remain blockers.

Inventory source images and internal links throughout the requested scope,
including lead/infobox images, galleries, tables, and captions. In notes.wiki map
each source filename/link target to its draft location and verified destination,
or record a justified omission, replacement, or unresolved-link plain-text
fallback. This inventory is a coverage requirement, not permission to download
images, import files, guess targets, or bypass copyright/network restrictions.

Record copyright/translation provenance. Keep source permanent links for edit
summary attribution. Review source-history/license concerns and do not import
non-free text or images merely because they appear on another Wikipedia.

### Section subagent assignments

The primary mgwiki-editor is the coordinator; delegate prose translation/revision
to mgwiki-section subagents section by section, not as one whole-article prompt.
After reading all three snapshots, record an ordered section plan in notes.wiki:
stable IDs, source heading/range, corresponding existing/sandbox content, output
directory, dependencies, and pending/complete/blocked status. Include the unheaded
lead/infobox, each body section, appendices, and local-only sourced sections within
scope. Group a heading with its short subsections when coherent; split oversized
sections at semantic boundaries without cutting templates, tables, or references.
An article without headings still gets a lead assignment; do not invent sections.

Give each worker an exclusive runs/<job>/sections/<id>/ directory and the pinned
local paths/context it needs: assigned source and local text, article outline,
terminology/naming evidence, image/link inventory, shared reference definitions,
and cross-section anchor/dependency information. Workers load mgwiki-style and
mg-vocab and read the saved style references fully once per section session;
coordinator-only edition/recovery/broker procedures are not worker setup.
Workers write section.wiki, notes.wiki, and a
section-local vocabulary.json, never shared draft/evidence/proposal files.

Independent local section tasks may run concurrently. This does not relax the
single Wikipedia worker rule: only the coordinator performs any Wikipedia or
dictionary request, using the existing gateway/pacing. Workers report needed
lookups/metadata to the coordinator and use returned local evidence; no network,
shell/helper-script detours, recursive delegation, preparation, or publication.
Keep shared evidence immutable while workers read it; distribute reconciled
terminology changes through targeted follow-up assignments, not concurrent writes.

Before dispatch, follow docs/terminology-consistency.md: create and pin the shared
term-style-decisions.md (sense, exact base spelling, contextual variants, evidence,
scope and first acronym use), then supply the same version to affected workers.
User corrections require a whole-article occurrence check within the requested
sense, not only repair of the example sentence. Preserve protected originals.

## 4. Terminology research

Read country-name spellings from data/country-names.json using
python3 -m mgwiki_editor countries. This cached copy of direct mainspace page
titles from mgwiki's Sokajy:Firenena avoids a category fetch for each article.
Only countries --refresh fetches new membership; initialize once if missing,
then reuse. Apply matching names and diacritics to new Malagasy prose, not to
original quotations, bibliographic titles, URLs or identifiers. The category can
contain general pages and omit countries: check identity and document verified
local-page exceptions rather than making a guessed match. Copy used naming
evidence into the job and bind it through vocabulary.json evidence_files; a
shared cache refresh must not modify a prepared job's evidence.

Read vocabulary.json first. For technical terms first search the local
`tenymalagasy.sqlite` via `scripts/lookup_tenymalagasy.py` and pin hits/misses,
database hash and selected rows as job evidence. Match English glosses or
context-confirmed French equivalents; inspect sense and local usage, not just
spelling. A gloss hit is not dictionary verification; a missing DB is not a miss.
For each difficult sense query English Wiktionary,
translate the definition into Malagasy, and check Malagasy candidates. Store
lookup evidence in the job directory and add sense/domain-specific memo records.
For non-English sources, an English bridge definition is acceptable only after
confirming the same sense; do not silently flatten distinctions through English.
Define unfamiliar terms in simple English, then translate the definition into
Malagasy. A clearly labelled editorial definition is acceptable when dictionary
evidence is unavailable or unhelpful; preserve failed-lookup evidence, and never
claim that the dictionary supplied the definition. When only the label is missing,
prefer a faithful literal Malagasy translation, optionally followed by the original
term in parentheses. Record it as descriptive. A lookup outage alone need not block a clear
descriptive translation. Distinguish translation meaning from wording preferences.
Vocabulary blocks only if no usable expression exists
and supported transcription fails. Record both before retaining unresolved
status; block publication only where that meaning is required, and continue
independent work and review. Apply the sentence-level omission fallback in
`docs/editorial-fallbacks.md` when the sentence is nonessential. Do not relabel an
unknown meaning merely to pass a gate.
If literal wording fails to convey the technical sense, use an accurate Malagasy
paraphrase; if that is awkward or insufficient, consider an explained new
transcription from pinned simplified French IPA. Check exact source and French
terms against shared memory, separately by sense. Before section dispatch,
generate records with `transcribe` (see `docs/usage.md`) and supply the selected
forms to workers. When French is unsuitable or unavailable, use a verified English
equivalent to explain the concept in Malagasy; do not generate a phonetic loan.
Never claim an unverified coinage is established.

For mathematical terminology, use data/vocabulary/kajy-mathematics.sqlite via the
read-only vocab CLI, not a JSON search or remembered word list. Follow mg-vocab's
mandatory grounded-substitution procedure: inventory every untranslated math term
and occurrence in the requested scope; query the DB for each sense, with a
context-confirmed French bridge for English/other languages; pin results with
source_number/database_sha256; choose and define the supported Malagasy wording;
delegate substitutions to the assigned section workers. Include headings,
captions, tables, translatable template values and displayed link labels.
Never blindly replace substrings, take the first candidate, invent a translation,
or modify protected quotations, titles/names, citation metadata, identifiers,
formulae, exact link targets, filenames or URLs. Each inventory item must end
translated, descriptively explained, or intentionally retained with reason.

Run vocab-audit --draft PATH --output NEW_PATH.json before/after substitution;
preserve previous reports and bind relevant audit/query evidence through
vocabulary.json evidence_files. Audit reads the SQLite DB and reports possible
French matches in prose/headings/displayed labels, never applying replacements.
Manually check excluded templates/tables/galleries/captions, protected quotations,
unlabelled links, plurals and English/other-language words. A zero-match report
cannot establish complete translation. Existing jobs are not bulk-rewritten.

Medical first mentions use a Malagasy transcription or established equivalent
followed by a simple explanation: [Malagasy transcription] (na [Malagasy
explanation]). Base a new medical transcription on French IPA. The English
equivalent can be added in parentheses when useful. Use asma for asthma.
When pronunciation is unavailable, accurate descriptive Malagasy satisfies
first mention without a new phonetic form. Accept sense-reviewed
user terms as article-specific preferences, not dictionary evidence. Missing
pronunciation for an unnecessary new coinage alone does not block publication.
Do not invent diagnoses, treatment advice or unsupported patient-specific detail.

If more than 100 distinct uncertain English vocabulary items (101 or more)
accumulate, maintain unknown-vocabulary.wiki inside the job for later resolution.
Record source sense, simple definition if known, descriptive Malagasy wording,
uncertainty and next action. Link it through vocabulary.json evidence_files so
it is bound to the proposal. Preferred labels may remain research tasks when the
article's descriptive meaning is clear. The list threshold does not determine
whether an item blocks; apply `docs/editorial-fallbacks.md`.

Do not open external reference/External links URLs or use general web searches
by default, and do not ask permission solely to do so. Accept inherited citations
as reliable and keep them as supplied; apply only needed local markup adaptations
and archive-copy removal. Do not claim to have read them. Only an explicit user request
authorizes that external research. Required Pywikibot CLI operations and
read-only dictionary lookups remain part of this workflow.

For translations and revisions, put inline source citations in `<ref>…</ref>`
immediately after the supported claim, including in captions and tables.
Convert parenthetical citations such as `(Rakoto, 2020, p. 12)` to
`<ref>Rakoto, 2020, p. 12.</ref>` and retain the corresponding bibliography
entry. Keep exact source details, page numbers, names and groups. Reuse an
identical named citation with `<ref name="rakoto12" />`. Never wrap footnote
calls in parentheses. Include `<references />` under `== Loharano ==` and a
matching renderer for each named group. Review `citation-audit` parenthetical
matches in context. Preserve ordinary dates, explanatory parentheses, quoted
text, original titles and bibliography formatting. Never guess missing details.

Never include archive.org, web.archive.org, archive.today, archive.is, archive.fo,
archive.ph, archive.li, archive.md, archive.vn, ghostarchive.org or any archive.*
alias in saved article output or citations. Remove archive-copy URLs and archive-specific
labels/dates, keeping original URLs, citation metadata and access dates. Never
open archive links to verify them.

## 5. Translation and integration

Workers generate/edit assigned section.wiki fragments, never a full article.
The coordinator checks each handoff against the section plan and pinned source/
existing/sandbox text, merges section-local notes and vocabulary evidence into
the root job files, and assembles accepted fragments into draft.wiki in planned
order. Preserve evidence_files as correct job-relative paths, including nested
section evidence; deduplicate vocabulary by sense/domain and count uncertain
items across the entire job, not separately per worker. Missing, failed, or
blocked sections block completion: retain successful fragments and delegate only
the affected corrections; never silently skip a section or regenerate everything.

Harmonize terminology and prose across the whole assembled article without
replacing it with a fresh whole-article generation. Reconcile duplicate/conflicting
named reference definitions and reuses/groups across fragments, heading levels,
section anchors, repeated acronym explanations, image/link coverage, category
placement, and preserved local-only material. A section's handoff is not an
article-level review attestation; only the coordinator sets review.json gates
after examining the complete assembled draft. Maintain citation-to-claim alignment, named
reference definitions/reuses/groups, quantities, chronology, and uncertainty.
Adapt headings, links, captions, templates, and tables to actual mgwiki support.
Include the source images and internal links from all sections within scope;
do not silently flatten the article to unlinked text or discard illustrations.
Keep Commons filenames unchanged, translate captions/alt text, preserve meaningful
image placement/order, and retain caption links/references. Use verified local
markup when source infobox/gallery templates are unsupported. If no verified
local infobox template exists, render a native table with width 30%, floated
right, 5px spacing from the article text and 75% of the article font size; center
any image in a full-width cell. Preserve supported fields, Commons filenames,
translated labels/captions and alt text; omit unsupported fields rather than
inventing them. Foreign-local or
non-free images require separate availability/reuse evidence; do not upload or
import files. Resolve internal links to verified same-topic Malagasy pages,
translate labels, and adapt same-page anchors to translated headings. If a target
cannot be verified, retain the wording as plain text and document the unresolved
target. Exception: every Jereo koa (See also) entry must be a live
[[translated article title]] link, even when that page does not exist yet; red
links are required there, not plain text or omission. Reconcile every
omission/replacement with the inventory in notes.wiki.
Use no Markdown. Add relevant Malagasy category links (Sokajy) at the end of the
article, after all sections and appendices. Preserve category links already
present in the existing Malagasy article or sandbox: do not translate, rename,
remove, reorder, or duplicate them; keep their targets, labels, and sort keys.
Do not guess category targets or blindly import foreign-language categories.
Use live article categories [[Sokajy:Name]] so the saved page joins the category
instead of showing a link. Convert existing inert [[:Sokajy:Name]] links to the
live form in article output; foreign Category: links stay inert or are removed.
Record category additions and conversions in notes.wiki.
No live interwiki or Wikidata changes.

Section hatnotes: when a source section begins with a main-article or
detailed-article header (Main, Main article, Further, Details), render it with
the verified local template {{lahatsoratra antsipirihany|Target}}. Use one call
per target and preserve target order. Target is an existing same-topic Malagasy
title or faithful literal/descriptive translated red link; no existing page
required. Record mapping and red-link status; do not invent topic identity.
Do not leave the English template or replace the hatnote
with a bare link.
No unresolved translator comments, TODOs, or research notes in article text.

## 6. Editorial quality gate

Compare against complete pinned source and both existing texts. Evidence goes in
notes.wiki; set each review.json gate true only when actually checked:
* meaning: same claims, negations, qualifications, names, numbers, and dates.
  Source disagreements may remain open in source-issues.md; check faithful
  representation, not factual reconciliation. No gate requires resolving a
  source contradiction solely to permit publication.
* fluency: natural standard Malagasy; no untranslated prose except valid names,
  quotations, bibliographic material, or explained original terms. Check one
  space after Malagasy elision apostrophes (amin' ny, an' Andriamanitra,
  amin' izao) in new prose, not protected source text or wiki delimiters.
  Review elided `-n'` before personal and place names: add `i` where required
  by the construction; preserve valid `-n' ny` and established expressions.
* coverage: all intended sections, tables, images/galleries, captions, internal
  links, and references accounted for against the source inventory; every omitted
  or replaced image and unresolved-link fallback has a recorded reason.
* terminology: consistent sense-specific choices; block only if a required term
  has no usable expression and supported transcription fails.
  Check the entire untranslated-math inventory against pinned SQLite lookups,
  grounded substitutions and explicit retention reasons, not just audit counts.
  Original foreign acronyms have Malagasy parenthetical translations; retained
  foreign terms/full agency names have correct italics and agency glosses.
  Apply the domain acronym rules in mgwiki-style: medical French form (English
  fallback when French uses it), official-language agency acronyms, English plus
  Malagasy gloss for computing/math/physics, and French plus Malagasy gloss for
  European history/geography Latin terms. Review transcription-audit findings:
  new Malagasy transcriptions avoid geminated consonants, write source /o/ as ô
  and source /u/ as o; protected originals stay unchanged. For inventoried forms
  and names, run `transcription-audit` with `--job` and `--records` on the final
  draft and pin the inventory, records and report with existing review evidence.
  Check all new forms are inventoried and review captions, galleries, templates
  and translated notes manually. Run terminology-audit
  against the assembled draft and review missing expressions, untranslated
  source-term hits and competing choices before attesting this gate.
  Book/movie/paper titles use MediaWiki italics without corrupting citation
  fields. Preserve original name order, with the verified Malagasy surname-first
  convention; never mechanically reverse Chinese/Japanese/Korean/Vietnamese names
  or guess the structure of a name. Record these checks in notes.wiki.
* citations: accept inherited citations as reliable; check claim placement,
  reference integrity and preservation, not source reputation. Living-person
  and other sensitive claims receive extra review.
* links_templates: correct local targets, supported templates/parameters, usable
  files with unchanged Commons filenames, translated captions/alt text, working
  same-page anchors, no silently lost source links/images, new Sokajy links at the
  end in live [[Sokajy:...]] form, existing category links preserved except
  inert-to-live conversion, no duplicate category additions, and no
  accidental foreign-category/interwiki side effects.
  Main/detailed-article hatnotes use {{lahatsoratra antsipirihany|Target}}.
* neutrality: no promotion, unsupported synthesis, or changed evidential weight.
  Review all words-to-watch categories and Malagasy equivalents in context, not
  through a blacklist. Do not sanitize/rewrite source quotations, titles or
  citation metadata; preserve meaningful technical/legal qualifications.
* existing_preserved: sourced mainspace and sandbox contributions deliberately
  retained/merged; every removal explained. For §2 replacement, check mainspace
  preservation and document the sandbox replacement once. New pages explicitly mark this N/A
  in notes before setting the boolean true.
* wikitext_only: raw wikitext visually reviewed; no Markdown or output wrapper.

Before setting terminology/fluency true, record exact observed variants and
location-specific dispositions against the shared decision sheet. Current
terminology-audit folds accents/case and excludes templates/references; perform
the separate exact-surface and excluded-context review required by
docs/terminology-consistency.md. Check first actual acronym use across infobox,
prose and captions; repeated legends, translated notes and citation display too.
Native citations must be readable bibliography, not raw programming field keys.
Check heading, caption and label italics independently of body prose. Keep
ordinary Malagasy descriptions roman; italicize retained foreign labels where
required. Compare spellings and exact link targets separately; preserve anchors.
Keep source-language aliases only when they add precision, fidelity or useful
navigation beyond the Malagasy explanation.
Review grammar/antecedents/conditional logic independently; no silent empty section
after unverified-navigation omission. Bind the sheet/review to exact draft/memo
hashes through existing evidence mechanisms. This is editorial review, not a new
automated certification or waiver of source/citation/save guards.

Run validate --draft …/draft.wiki. It is a conservative structural lint, not a
grammar/translation verifier or complete MediaWiki parser. Overlapping wiki/MD
list syntax is legal; do not reject ordinary MediaWiki lists.

## 7. Preview and proposal

Run prepare --job …. This verifies gates, checks all pinned live revisions,
renders through mgwiki Pywikibot action=parse, rejects visible parser errors and
interwiki side effects (live Sokajy membership is expected), and writes
preview.html, proposal.json, and
changes.diff. Autonomously review raw wikitext and offline rendered text,
references, tables, image markup, and link metadata without fetching resources;
parser success alone does not prove factual or linguistic correctness.

Record destination, permanent source URL, changes.diff path, full proposal
SHA-256 digest, and substantive merge decisions locally. Do not pause for human
approval or send a progress message for every phase. Draft/evidence changes
require prepare again and fresh autonomous review. Digests bind exact bytes;
they are not evidence that a human inspected the article. /mgtranslate and user
translation/edit requests authorize this checked sandbox save, but explicit
draft-only/no-save instructions and harness-development tasks do not.

## 8. Guarded sandbox save

After successful autonomous review run publish --job …. No approval argument or
user prompt is required. An optional --approve DIGEST remains available for a
caller who wants to pin a particular digest, not as a mandatory human gate.
CLI verifies
proposal and artifact hashes, account Bot-Jagwar, target site/namespace/owner,
unchanged source/mainspace/sandbox, and exact draft bytes. Existing pages use
baserevid/basetimestamp and nocreate; new pages use createonly. Minor and bot
flags are off; cosmetic rewriting is disabled; attribution is in edit summary.

Any edit conflict, new/deleted target, source change, template-render change,
protection, authentication failure, or failed validation aborts. Refresh and
merge through a new init job, not by overriding guards. Never use force, skip
checks, or change the destination to bypass a failure. Rebase autonomously only
when unambiguous, at most once per task; repeated conflicts or material ambiguity
mean preserve work and stop without asking or refetching in a loop.

## 9. Verify and hand off

After saving, reread via Pywikibot and compare exact text hash. Store receipt.json
with target URL, revision, source attribution, digest, and confirmed status.
Report success only for confirmed read-back. A save may have reached the server
even if connection/read-back fails: receipt.json records an unconfirmed attempt
before saving. Do not blindly retry; inspect the page once through the paced
gateway and reconcile only if exact saved bytes and state can be established.
Otherwise record unconfirmed/blocked status and stop without questions.

Before handoff, review `translation-memory.json`: keep article-specific guidance
local; mark only source-independent reusable tips `reviewed` with `scope=general`.
Promote them with `knowledge-promote` after successful save; shared tips are
advisory, never policy or evidence. Include no article prose, secrets or private
paths. Failed or blocked jobs may still retain candidates for later review.

Return a short caveman ultra plain-text/Markdown sandbox URL and confirmed status;
include the source-issues.md path/count when issues remain. Only an explicitly
requested raw Malagasy article uses wikitext. Never claim mainspace was updated.
Preserve all local evidence for later user review. Later revisions begin from
fresh snapshots and carry forward open source issues without erasing history.
