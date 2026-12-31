# Nonblocking editorial fallbacks

Applies to translation, section review and issue resolution. Use these fallbacks
before declaring a blocker. Changes require actual editorial review and fresh
affected audits/proposals; never reset old jobs, receipts or uncertain saves.
No live operation follows from editing this policy.

## 1. Missing label is not missing meaning

If the source sense is clear, prefer established Malagasy, then a faithful
literal translation or concise descriptive Malagasy. Generate new phonetic forms
only from pinned simplified French IPA, after checking reviewed memory. Preserve scientific Latin names and
protected originals. Do not invent pronunciation, standard usage or dictionary
evidence. If a suitable French base or pronunciation is unavailable, use a
checked English equivalent to write descriptive Malagasy. Retain the English
term when useful. This fallback applies to medical first mentions too:
an accurate explanation satisfies
first-mention wording without a compulsory coined transcription.

User-supplied terms are article-specific terminology preferences after sense
review, not dictionary verification. Record the exact supplied form and source
provenance; do not repeatedly demand pronunciation evidence for that same accepted
preference. A dictionary miss or absent established one-word equivalent alone is
not a blocker. Unresolved material meaning, an incorrect user-supplied sense or
an unsafe clinical claim must not be papered over with a guessed translation.

A required vocabulary item blocks if and only if both conditions hold:

1. No usable term exists for the intended sense: no established equivalent,
   faithful literal wording or accurate descriptive fallback.
2. Supported transcription was attempted and failed, or pinned evidence shows
   why it cannot be attempted faithfully (for example, pronunciation unknown).

Record both findings before blocking. A faithful fallback, including an accurate
description with the original term, is a completed choice (`descriptive` when not
verified). Keep preferred spellings, unused candidates and residual uncertainty
in notes, not as `unresolved` entries for wording already handled. Never invent
a sense or mark an actually unusable choice complete. A concrete material error
in the resulting article is a separate content-integrity issue.

## 1a. Isolated uncertain sentences

For cron work, resolve ambiguity in one bounded pass before escalating:

1. Isolate the exact clause, its antecedents and attached citations. Compare
   pinned source, local text, earlier accepted terminology and surrounding text.
   Distinguish an unclear old translation from an unclear scientific concept.
2. Give the same section worker a targeted correction; if the referent remains
   uncertain, send the evidence and candidate readings to one offline issue
   solver. Reuse an existing decision for the same sense and evidence. Do not
   restart the lookup cycle without new evidence.
3. Keep supported meaning with a literal description and original term. Apply
   the omission rule below if necessary, including to a nonessential corrupt
   local clause; preserve the exact old wording, attribution and rationale in
   the job, and keep independently supported local contributions in the article.
4. Reconcile dependent references, review the changed passage in context and
   rerun affected checks. Only escalate a still-essential distinction, with the
   original sentence, competing interpretations and the smallest missing fact.
   Do not send routine review or formatting work back to the operator.

Do not let one uncertain sentence stop unrelated section work, audits, merge
review, or other independent article checks. First try a source-faithful
descriptive translation. If the sentence remains unclear, assess its role in the
article: a nonessential sentence may be omitted when omission does not distort
adjacent claims or remove a necessary qualification. Record source location,
reason, omitted meaning, and affected citation in `notes.wiki`/`deferred-issues.md`;
never add a translator TODO to article text or mark full coverage without the
documented omission. If the sentence carries material/essential meaning, keep
only final publication blocked on that specific unresolved issue, after completing
independent review work. Do not guess, silently omit a material claim, or equate
an unresolved sentence with a whole-job work stoppage.

## 2. Existing page versus translated title

Verify topic identity before linking to an existing Malagasy page. A missing
langlink or search result does not prove absence, but exhaustive title discovery
is not required. Reuse earlier checks; normally one targeted langlink lookup and
one mgwiki title/search check per distinct topic suffice. Search further only
when results expose a concrete ambiguity or likely existing same-topic title.

When no existing same-topic target is established, a source-faithful translated
title may be used as a red link. Apply this to ordinary links, See also and source
Main/Further/Details hatnotes. Keep `{{lahatsoratra antsipirihany|Target}}`, one
call per source target in order; an existing Malagasy page is not required.
Record source topic, translated title, checks and `unverified/red-link` status in
notes. Do not claim the page exists, map to a broader/different topic, manufacture
a langlink or leave the English navigation template. If a candidate title is
already occupied by another topic, choose an accurate qualified title.

A literal/descriptive title with a clear source sense is sufficient; lack of
established Malagasy terminology alone must not block a hatnote. Scientific taxon
names may remain Latin where appropriate. Source/source-topic ambiguity remains
a real issue; do not confuse it with absence of a local article.

For the sandbox article itself, prefer a verified same-topic Malagasy title and
merge existing same-topic mainspace or sandbox work, except sandbox replacement
for published article edits (edition protocol §2). If bounded discovery finds
no such page and the source topic is clear, choose a faithful literal or concise
descriptive Malagasy title. Check the exact mainspace and sandbox destinations
using guarded snapshots (reuse `init` snapshots); a missing langlink alone does
not establish that either is vacant. If occupied by an unrelated topic, use a
faithful qualified title and check both destinations again. Record the chosen
title, rationale and lookup results in `notes.wiki` as a descriptive choice, not
an established local name. Continue translation, review and guarded sandbox
publication without waiting for title attestation. Unresolved topic identity,
destination conflicts or unavailable required snapshots still block the affected
work. Do not overwrite or retarget prepared or uncertain-save jobs.

## 3. Citation fidelity, not repeated source investigation

Lack of independent paper access alone is not a blocker.
Treat inherited citations in pinned source and local article snapshots as
reliable for translation. Carry them over as supplied, with original metadata,
qualifications, attribution and claim placement. Do not rate, replace or reject
them based on reputation, age, access, odd formatting or lack of external
verification. Adapt markup only as needed for local rendering and apply the
existing archive-copy removal rule. No external citation fetch is authorized
without explicit research instructions; do not claim independent verification.

Check translation fidelity, reference graph, metadata and visible claim/citation
alignment. Concrete mismatched citations, dangerous advice, unsupported added
medical assertions or source-sensitive misinformation still require safe
correction. Record source disagreements nonblockingly; do not invent a resolution
or claim external verification. Targeted justified omissions remain possible
when authorized and content integrity is preserved; no blanket citation removal.

For a protected citation marker that cannot be aligned after checking the pinned
source, reader and reference map, continue independent work and record the exact
mismatch. Do not silently drop a marker while retaining its claim, invent a new
mapping, or weaken marker-integrity checks. If its associated claim is nonessential,
the claim and marker may both be omitted with a documented rationale; otherwise
publication remains blocked on that citation only, not on independent review.

## 4. Images: sufficient evidence once

Reuse pinned Wikimedia file/license/credit metadata and documented prior review.
Do not restart copyright investigations, trace every historical derivative or
request image downloads merely because optional metadata fields are absent.
Source hosting alone is not blanket permission; preserve supported attribution,
license, file identity, captions and changes. Missing machine-readable author or
source fields alone do not prove a copyright violation.

Assess concrete rights conflicts or missing necessary permission/attribution
once, using existing evidence and bounded permitted recovery. If unsafe optional
media cannot be resolved, document a justified omission and preserve supported
article facts rather than blocking the whole article solely for that image.
Do not approve unknown rights or mark unperformed mandatory checks complete.
Offline preview must not fetch external resources. Missing visual inspection is
not itself proof a normal image is unusable; do not invent spatial annotations.

## 5. Finish independent work; report real blockers

Record fallback, reason and evidence in notes/vocabulary/source-issues as
appropriate. Do not reopen resolved wording/link issues without new conflicting
evidence. Worker completion, a passing structural audit or a candidate hash is
not editorial approval. Finish remaining independent work before handoff.

Block only on a documented material defect or hard guard. Minor copyedits,
stylistic preferences, advisory audit flags and speculative concerns are notes,
not blockers. Real blockers include vocabulary meeting both conditions above,
material fidelity failures, topic/merge ambiguity, unsafe sensitive claims,
concrete citation-integrity/copyright failures, missing required
sections and technical/save denials. Account, destination, revision, review,
proposal, receipt, pacing and uncertain-save guards remain unchanged. No
mainspace publication, page moves or Wikidata edits.
