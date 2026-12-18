# Recalculate Malagasy's sample score

Read-only script; no wiki edits. Uses `mgwiki_editor.core.Wiki` and its shared
transport: **at least five seconds between request starts**, including ancillary
Pywikibot requests, plus a shared ten-second minimum between non-mgwiki API
requests across hosts/jobs. Server cooldowns take precedence. No internal retry loop.

From the repository root, using the existing Python environment:

```bash
python3 -m mgwiki_editor.sample_score --output runs/sample-score-2026-12-12
```

Equivalent script: `python3 scripts/recalculate_mg_sample.py --output PATH`.
Use a **new output directory for each fresh measurement**. Existing directories
are refused unless explicitly resuming or rescoring offline.

After interruption or HTTP 429, wait until the server cooldown expires, then:

```bash
python3 -m mgwiki_editor.sample_score --output runs/sample-score-2026-12-12 --resume
```

Resume reuses successful reads; it does not refresh them. The report records the
first and last retrieval timestamps, so a resumed run may span several dates.
Do not loop retries or bypass transport denials/cooldowns.

Recompute entirely from a completed cache, with no network or credentials:

```bash
python3 -m mgwiki_editor.sample_score --output runs/sample-score-2026-12-12 --offline
```

## Outputs

- `sample.json`: pinned manifest, checked on resume.
- `query-<sha256>.json`: request, response, retrieval time and response digest.
- `report.json`: score, class counts, mean and median article size,
  excluded-English count, provenance and
  comparison against the dated reference ranking.
- `articles.json`, `articles.csv`: all 1,000 items, current Malagasy targets,
  revision IDs, timestamps, character counts and classifications.

Incomplete reads, hidden revisions, non-mainspace targets, changed resolver IDs,
API warnings/continuations and corrupt caches abort instead of inventing absences.
Reports are written only after every item is accounted for. Existing artifacts
are not overwritten with different bytes. Preserve a stopped run; use a new
directory if its cache is damaged or the manifest changes.
Running `--offline` on a completed run from before size metrics were added writes
`report-with-sizes.json` alongside the original report without overwriting it.

## Pinned sample and method

`data/wikipedia-sample-1000.json` contains the 1,000 Wikidata IDs from Meta sample
revision **31182226**, source-method revision **31128391**, and resolver titles
verified **12 December 2026**. No runtime Meta/Wikidata transport or raw HTTP is
needed: English/French Wikipedia `pageprops` verifies each exact item ID;
`langlinks` supplies its current Malagasy title. Resolver queries deliberately
do **not** follow redirects: some sample IDs are attached to redirect pages.
Malagasy article redirects are resolved explicitly by the API.

This is a fixed-sample comparison, not automatic tracking of future Meta sample
changes. To update the sample, separately research the new Meta revision and
verify all 1,000 IDs/resolvers; pass the validated manifest with `--sample PATH`
and start a new output directory. If one resolver stops matching its pinned ID,
verify a replacement English/French title rather than counting the item absent.

Malagasy weight: **1.0**. Counts use Unicode characters, not UTF-8 bytes or rendered
prose. Comments/interwiki handling reproduces the linked historical script,
including its comment-delimiter quirk. English-copy detection likewise retains
the original word list and thresholds. Classes: zero = absent; 1–9,999 = stub;
10,000–29,999 = article; 30,000+ = long article. Only linked mainspace pages count,
never sandbox drafts.

`mean_article_size` and `median_article_size` use weighted Unicode character
counts for non-absent, non-English-flagged entries in the sample. Both are `null`
when no articles qualify. Neither changes the score.

Raw score = `stubs + 4*articles + 9*longarticles`. The historical source excludes
English-flagged entries from both class counts and the denominator; `score`
reproduces that behavior. `score_fixed_1000 = raw_score / 90` also reports the
fixed-1,000 denominator described on Meta's main page. They agree when no entries
are flagged. Scores measure length/coverage, not editorial quality.

Reference rank is against **5 December 2026** scores; other Wikipedias are **not**
refreshed. It is not a new official global ranking. This script never updates Meta.

## Daily progress report

`python -m mgwiki_editor.progress_report` creates a preview without a wiki write.
Add `--cached-score runs/SAMPLE-RUN` to render from a completed score snapshot.
Use the dedicated Python environment at
`~/.local/share/jagwar/progress-report-venv` with Pywikibot, `mwparserfromhell`,
and `requests-oauthlib` for the configured OAuth login.
Set `PYWIKIBOT_DIR="$HOME/.pywikibot"`; Pywikibot handles its own login configuration.

The host cron calls the module with `--scheduled --publish`. The Europe/Paris
schedule has two local candidate hours (22 and 23); the UTC check admits only the
21:00 UTC run. The job updates only
`Mpikambana:Bot-Jagwar/Fandrosoana amin'ny fanoratana ireo lahatsoratra fototra`.
It uses no LLM. A lock prevents overlap. Score evidence, previews and receipts
are retained under `runs/sample-progress/`. The Meta Popular Articles comparison
is fetched through Pywikibot at bootstrap and refreshed on or after the 6th UTC
day of each month. If refresh fails, the last valid cache remains dated in the report.

First publication requires an absent destination. Later writes require the
exact last confirmed revision and content. Manual edits, redirects or uncertain
saves stop publication; inspect local and live evidence instead of replaying writes.
An unconfirmed prior save does not stop daily scoring or rendering. The script
saves the candidate in that day's `publication-blocked-*` directory and exits
nonzero without attempting a wiki edit. Omit `--publish` for manual previews.

Run `python -m mgwiki_editor.progress_report --reconcile` in the same environment
to check an unconfirmed save. It compares the original receipt and local report
and preview hashes, then reads the live page. Only a new revision with an exact
match confirms the save and updates local publication state. A missing, unchanged
or different revision leaves publication blocked. This command never edits the
wiki or overwrites the original receipt.
