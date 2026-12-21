# Terminology consistency doctrine

Mandatory for new translations and authorized revisions. Coordinator reads this
doctrine and owns article-wide decisions; section workers receive its relevant
contract/choices with their assignment, not another full coordinator guide.
The supplied contract covers grammar/meaning first, one base choice per sense,
exact spelling, contextual/protected exceptions, shared first-use locations and
occurrence reporting. Workers apply it offline; no added tools or authority.
No live edits, old-job migration, authority upgrade or save-guard change follows
from this document. Preserve frozen proposals, receipts and evidence.

## Findings and authority

Local regression cases, not dictionary authorities:
- Tranonkala: `runs/tranonkala-review-20261130/revision-request.md` and
  `review-decisions.md`: repeated acronym glosses; data/database and
  cache/archive confusion; section-local synonyms; visible citation keys.
- Fiteny hindi-ordo: `runs/hindustani-fixes-20261130-request.md`,
  `runs/hindustani-fixes-20261130/evidence/whole-article-review.md` and section
  notes: accent/spelling drift, competing technical labels, awkward descriptive
  phrases, grammatical voice/antecedent errors and empty navigation-only sections.
  Original requests and source evidence outrank a derived checklist when its
  encoding or wording differs. Read/write UTF-8 explicitly; preserve originals.

User corrections establish project preferences within their stated sense/scope,
not dictionary verification or community consensus. Same-topic established local
usage informs a choice, not an article fact; a page title need not be the best
running-prose label. Dictionary definitions require sense review, especially
machine-generated entries. Never promote a user preference or one article's
wording to `verified` without the relevant evidence.

For new technical senses, first query the *local* `tenymalagasy.sqlite` index
through `scripts/lookup_tenymalagasy.py`, before remote dictionary lookups or
the mandatory Kajy mathematics lookup. Example (create the job evidence directory
first):

```bash
PYTHONUTF8=1 python3 scripts/lookup_tenymalagasy.py --language en \
  --term gradient --output runs/JOB/evidence/tenymalagasy-gradient-en.json
```
Search English glosses and, if context confirms the French equivalent, search
French glosses with `--language fr`. The archive contains Malagasy headwords and
English/French index glosses, not reliable technical definitions; match candidates
to intended domain/sense and established local usage, then follow normal dictionary
checks. A hit is not verification; a miss does not prove no Malagasy term exists.
Truncated results need review. A missing or unreadable DB is an error, not a miss:
record the blocker and continue independent work without invented evidence.

Pin each relevant result, including misses, inside the job: database SHA-256,
page URL, row position, fetched_at, source wording and selection/rejection reason;
link the JSON in vocabulary.json evidence_files. Supply bounded local evidence
and sense decisions to offline workers; they cannot query SQLite or fetch pages.
Math still requires the separate Kajy SQLite lookup and its provenance. Never
copy whole archived pages into prose, cite glosses for article facts, recrawl
this site per article, change prepared evidence, or retroactively rewrite jobs.

## When vocabulary blocks progress

Unknown material meaning still blocks publication if indispensable and unresolved
after the fallbacks below. Continue independent work.

If the source sense is clear but required checks yield no suitable established
equivalent, use a **literal Malagasy translation** first and continue. Translate
the meaningful components of the term, adjusting order, inflection and linking
words to natural Malagasy. Check the result in its sentence against the pinned
definition. Keep the original in italics on first use if it clarifies the sense.
Do not defer a section or repeat searches solely for a preferred label.

Record `status: descriptive` and explain the literal choice in `reason`, with
the usual evidence and definitions. Share one base expression per sense. Do not
claim established usage. Keep domain-specific rules, especially medical first
mentions, and protect names, quotations and citation metadata.

If a literal rendering misleads (e.g. an idiom) or obscures a distinction, use
one accurate Malagasy paraphrase. Only if that is insufficient, consider a cautious
Malagasy transcription with a clear first-use explanation: base on suitable French
term first, English when French is unavailable, unsuitable or misstates the source.
Record the source language; follow mgwiki-style's no-gemination, /o/→ô and
/u/→o spelling and transcription-audit; never guess pronunciation or mark an
unverified coinage established. Dictionary/DB outages do not waive material-
meaning and publication guards; preserve protected titles, quotations, links,
citations and identifiers.

## 1. Decide before dispatch

Coordinator reads `mg-vocab`, applicable user corrections, local naming evidence
and relevant reviewed memories. Before section assignment, create a job-local
`term-style-decisions.md`, linked from notes.wiki. Required rows:

| Item | Record |
| --- | --- |
| Concept | Source term(s), domain and context-specific sense |
| Choice | One preferred Malagasy base expression and exact spelling/case |
| Variation | Permitted inflection, short form or context-specific variant, with reason |
| Avoid | Competing forms to review in this sense, not a global blacklist |
| Scope | Infobox/body/headings/captions/tables/notes/display labels; protected exceptions |
| Grounding | User instruction, pinned local usage/dictionary/source evidence; honest status |
| Coverage | Assigned sections and first acronym/agency expansion location |

Reuse existing vocabulary.json sense records; do not invent a second machine
schema or require new unsupported CLI fields. Put one base choice per sense in
`chosen_expression`; document variants separately in the decision sheet. New
records must not hide undecided alternatives in slash/semicolon lists. Existing
compound records remain intact until a separately reviewed, lossless revision.
One source word can have multiple senses; multiple source labels can share one
concept. Compare both, not merely identical English strings/domain keys.

Choose the shortest clear established equivalent that preserves meaning. Explain
once when needed; reuse the chosen label afterward. A descriptive paraphrase is
a fallback, not permission for each section to coin a different definition.
Reject literal calques that change meaning, even if words individually match.

## 2. Working defaults from these reviews

Defaults for the specified senses in new prose; not blind substitution rules.
Explicit user choices and verified topic-specific distinctions take precedence.
Retain original titles/quotations, linguistic examples, romanizations, IPA,
identifiers, URLs, filenames and exact link targets. Translate display labels.

| Sense | Preferred expression / distinction |
| --- | --- |
| Official status | `ôfisialy`; distinguish `tenim-pirenena` from `fiteny ôfisialy` |
| Indian adjective | `indianina`; not automatic replacement inside names/titles |
| Standardized language form | `manara-penitra`; process remains `famaritana fenitra` |
| Old Hindi | `fiteny hindy taloha` |
| Literature, Hindustani article | `literatiora`; literary language labels may use `an-tsoratra` |
| Aspirated consonant | `renifeo arahin' ny tso-drivotra` |
| Plosive | `renifeo mipoaka`; aspiration and breathy voice remain distinct |
| Fiji Hindi, Hindustani article | `fiteny hindin' i Fijy`; keep broader Hindustani identities distinct |
| Script names in prose | `Devanagari`, `Nastaliq`; original scientific forms stay exact |
| Religion/practitioner in ordinary prose | `silamo`, `sofy`; sentence-initial capitals allowed |
| Established spellings | `fanjanahantany`; `tononkira`; `antenatenany` |
| New-prose guillemets | `«x»` consistently; preserve punctuation/spacing in original quotations |
| Gulf in reviewed regional context | `Hoala`; do not infer territorial naming/sovereignty |
| Hypertext | `lahatsoratra misy rohy` |
| Document | `tahirin-kevitra` |
| Data / database | `angona` / `banky angona`; never conflate |
| Cache / archive | `tahiry vonjimaika` / `tahiry maharitra`; define technical role, not duration alone |
| Browser cookie | `tahiry kely tehirizin' ny mpitety`; not synonym of cache/archive |
| Computing client / client computer | `rindrankajy mpangataka` / `solosaina mpangataka` |
| Web application | `rindranasa an-tranonkala` |
| Interactive form | `taratasy famenoana azo ifaneraserana` |
| Communication protocol | `fitsipika fifandraisana`; an IP address is not itself a protocol |
| Billions | `miliara`; preserve quantity and source precision |

Do not generalize these choices across unrelated domains: client can mean a
customer; standard can mean a norm, not a standardized language; cache/archive
labels require context. Repeated map legends must use the same category wording
and colors when they encode the same distinctions. Preserve modifiers such as
Western in Western Europe; spelling normalization must not broaden geography.

Computing acronym expansions occur once at first actual mention, including an
infobox or caption that precedes the body. Later sections use the bare token;
section boundaries do not restart first use. Maintain an article-wide first-use
map for agencies too. Repeat a gloss only for a genuinely standalone reader need,
with an explicit reason; protected original titles/quotes remain unchanged.

## 3. Worker contract and reconciliation

- Supply the same decision sheet/version to every affected worker. Workers report
  conflicting local choices or missing evidence rather than silently diverge.
- Apply grammar appropriate to each occurrence; common terminology does not mean
  identical sentences. Report all changed locations and deliberate exceptions.
- Coordinator compares section handoffs and actual assembled occurrences, including
  infobox values, alt text, tables, legends, notes and display labels. A merged memo
  or worker status alone proves neither choice agreement nor application.
- Send corrections to the same section worker; update root choices/evidence after
  acceptance. Never normalize whole raw strings across protected contexts.
- Keep shared reusable preferences advisory until reviewed for the new job. A
  user correction triggers a whole-article occurrence check for that sense, not
  only repair of the quoted sentence. No unrelated article rewrite authorized.

## 4. Grammar, citations and navigation are separate checks

Fix meaning and grammar errors first, then harmonize terminology and presentation.
Consistency must not spread an incorrect sense or an ungrammatical construction.

Terminology agreement cannot certify grammar. Review voice/relativization (the
relativized participant must fit the Malagasy construction), explicit antecedents,
tense in historical accounts, preposition/complement selection (`miaraka amin' ny`,
causal `satria` with a clause), possession versus geographic location, list grouping
and conditional logic. Read complete sentences after substitutions. Repair a calque
without dropping a qualification: nasalization must not become nasal-only airflow.
Malagasy translated quotations may be improved for fidelity/grammar; originals
remain exact. Linguistic sample/gloss corrections need separate source comparison
and explicit correction provenance, never a vocabulary normalization shortcut.

Use a source-aligned grammar pass on new translations and grammar-only edits.
Check the whole sentence and its neighbors, including prose in captions,
tables, and notes:

- **Roles and antecedents:** identify actor, affected entity, and what each
  pronoun, relative clause, or modifier describes. Repeat the intended noun or
  restart the clause if a nearer noun could take the modifier. Distinguish
  ability, intention, and actual action. In etymologies, name the original word
  and language rather than attaching its origin to the Malagasy headword.
- **Parallel structure and scope:** read the phrase governing each list. Use
  nouns in noun slots or recast the list as parallel predicates. Check what
  each negation, exception, and condition governs. Where the source excludes
  both events, make both negatives clear; retain genuine alternatives.
  Distinguish examples from causes or consequences.
- **Comparisons and time:** compare the same measured property on both sides.
  State ratio order and basis when the source gives them; retain thresholds,
  signs, units, and qualifications. Distinguish a state attested *by* a date
  from an event *in* that year, a decade from a single year, and a forecast
  from an observed outcome.

Record material grammar corrections with source and draft locations and the
meaning preserved. Fix in context; do not replace connectors, pronouns, or
verb forms globally. Keep protected wording and citations attached to the same
claims. Log source ambiguity separately rather than resolving it by grammar.

Citation metadata is not exempt from presentation review. Render semantic native
bibliography or a verified local citation template; do not expose raw keys such as
`editor1`, `access-date`, `url-status` or `df`. Use Malagasy role/access/archive
labels and readable dates, preserving date meaning, original titles/authors/quotes,
identifiers and exact URLs. Operational display flags may stay in pinned conversion
evidence; do not silently discard bibliographic/access data. Source live/dead status
is not a fresh availability check. Compare values/reference graph/URLs and inspect
actual rendered references. No external reference/resource fetch is authorized.

Apply docs/editorial-fallbacks.md to Main/detailed-article targets: use a verified
existing same-topic title or faithful translated red link when no local target
is established. No existing page required; missing langlinks do not prove absence.
Record topic/title mapping and red-link status, preserving source navigation and
order; never invent topic identity or silently remove its only navigation.
Every See-also title remains linked, including approved red links. Topic/merge
ambiguity and publication guards remain; missing local labels/pages alone do not
block a source-faithful translation.

## 5. Evidence required before review gates

Run `terminology-audit`, then perform a separate exact-surface review. Current
matcher folds case/diacritics, compares memo strings, and skips templates,
references, quotations and other contexts: zero conflicts cannot distinguish
`ofisialy` from `ôfisialy`, check acronym first use or prove complete consistency.
Inventory exact observed spellings/variants and their locations across the whole
raw draft; inspect excluded contexts manually and in the offline preview.

For each finding/variant record: location, actual wording, intended sense, decision
(corrected / justified grammatical variant / protected original / unresolved), and
reason/evidence. Do not dismiss dozens of findings collectively as “inflection”;
do not force exact repeated prose merely to zero a matcher. Harmless inflection and
protected originals may remain; unexplained same-sense drift must be corrected
before terminology/fluency attestations. Block on vocabulary only if neither a
usable term nor supported transcription works; see `docs/editorial-fallbacks.md`.

Record final draft and memo hashes with the decision sheet and occurrence review;
bind them through existing editorial-state.json review_evidence or direct memo
evidence_files. Inspect actual raw/rendered spelling, first-use glosses, citation
display, inter-reference spacing and nonempty sections. Structural lint, automated
counts, dictionary hits and a successful save are not language-quality approval.
Changed draft/choices invalidate affected review and require fresh preparation.
Preserve all exact-byte, revision, receipt, cooldown and sandbox guards.

## 6. Review every section; gate only on material defects

Give the reviewer each complete pinned source/draft section pair, relevant
sense decisions and any context needed to interpret it. Don't replay unrelated
sections, raw lookup batches or prior transcripts. Compare meaning before style:
check who did what, to whom, in which direction, by how much and under what
conditions. Fluent prose is not proof of fidelity. Check numbers, formulas,
units and citation structure with available local audits; inspect mismatches.
Scripts cannot verify claim-to-citation alignment. Use `offline-audit --reuse`
only for eligible unchanged reports.

Report exceptions, not a second draft or a back-translation. Use `PASS` for a
reviewed section with no findings, or one line per finding:
`FIX` or `LOG` | location | intended meaning or requirement | defect | action.
Keep section coverage and reviewed hashes on disk. A compact report does not
replace reading every section or reviewing the complete assembled draft.

- **`FIX`:** Repair before publication. Examples: reversed claim, wrong entity,
  missing material qualification, broken citation binding, or loss of sourced
  local text. Pin the exact passage and evidence. If repair remains blocked,
  record it in `deferred-issues.md` and finish independent work.
- **`LOG`:** Record and continue. Examples: awkward but accurate phrasing that
  meets fluency requirements, preferred terminology when a faithful descriptive
  term works, approved same-topic red links, or source disagreement faithfully
  preserved. Put inherited source issues in `source-issues.md`. Do not wait for
  zero findings or investigate inherited citations just because they look odd.
  Concrete citation-integrity defects still require repair.

Resolve `FIX` items in the same run with targeted corrections through the
assigned worker. Recheck changed sections, affected dependencies and audits;
retain accepted unrelated work. Review the full assembled article and exact
prepared raw draft and offline preview as usual. No extra sign-off round.
`LOG` is not a waiver: all existing editorial gates and account, revision,
merge, pacing, proposal, read-back and uncertain-save guards still apply.

Test workflow changes on short pinned source/draft pairs: known reversals,
wrong entities and citation defects from the Thermodynamics, Special Relativity
and Agriculture reviews, plus correct controls. Track critical misses, false
alarms and total tokens per accepted section, including repair passes. Adopt
token reductions only if review coverage and defect detection hold.
