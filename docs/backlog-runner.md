# Autonomous backlog runner

`mgwiki-backlog` turns `popular-articles.wiki` into a resumable dataset and runs
one pre-authorized `mgwiki-editor` article per invocation. It is intended for a
private cron schedule, not for tests or shared CI.

## Build and inspect

```bash
make backlog
./bin/mgwiki-backlog init
./bin/mgwiki-backlog status
```

`init` parses the wikitable into `data/backlog/popular-articles.csv`. Both the
source table and `data/backlog/` are ignored by Git. `init` can be rerun after the
table changes: execution history is preserved by QID, and rows removed from the
table become `retired`.

The only flags are:

| Flag | Default |
| --- | --- |
| `-model` | `openai/gpt-6-sol#medium` |
| `-fallback-model` | `deepseek/deepseek-flash` |
| `-timeout` | `4h` |

## GPT-6 Luna medium: bounded continuation

Build with `make backlog`. For the managed cron entry, selecting
`-model 'openai/gpt-6-luna#medium'` activates four ordinary turns per new article
plus at most one same-session repair turn within the original timeout.
The legacy low variant also supports checkpoints.
Keep `-fallback-model 'deepseek/deepseek-flash'` for provider startup failures.
`./bin/mgwiki-backlog status -model 'openai/gpt-6-luna#medium'` inspects the
queue only. `run` starts real authorized article work. Do not run `init` to
resume an article or to change the model.

Each turn gets one concrete objective. The initial prompt requests an explicit
checkpoint; the runner supplies the next task using the same session ID, job,
queue lock and remaining timeout. Each checkpoint also requires `next-actions.md`
and matching job/source metadata. The CLI must retain its session storage.

| Final text of turn | Minimum evidence for continuation | Next task |
| --- | --- | --- |
| `CHECKPOINT planned` | Nonempty section plan | Translate and assemble |
| `CHECKPOINT repair-units` | During assembly only; current unit input and response hashes in `unit-check.json` | Repair failing IDs only, then assemble |
| `CHECKPOINT assembled` | Section fragments and draft | Resolve issues and audit |
| `CHECKPOINT audited` | Root draft audit reporting no failed checks | Independent review, prepare, preview and single guarded publication |

See [translation units](translation-units.md) for the local worker contract and
archive cleanup. The checkpoints are progress signals only. The runner never sets editorial gates.
Each signal must come from the expected session's final text event immediately
before a clean stop. A blocked result, existing proposal or receipt, malformed
log, wrong session, missing artifact, unexpected phase or timeout ends the loop.
There is no automatic replay of the last turn or recovery from a process crash.
The original log and `after-<stage>.log` files remain in the control directory;
the attempt JSON records `continued_stages` and `last_log`.

### Handling recurring failures

- **Long articles:** keep numbered review ranges and hashes on disk. Resume the
  next stage without treating notes as proof of completed editorial checks.
- **Legacy wording:** isolate the unclear clause with its citation and source
  comparison. Reuse local evidence and one bounded solver pass. Translate a clear
  sense descriptively. Escalate an unknown substantive claim with its exact
  context rather than inventing an organ or silently deleting local work.
- **Pre-init failures:** inspect the linked deferred memo. Distinguish an existing
  publication/move from a new article by revision history, never by redirect alone.
  Respect service cooldowns. Do not blindly retry either case.
- **Trailing newline:** the cron-scoped root `offline-audit` removes terminal CR/LF
  before review. `prepare` rejects a reintroduced newline. A differing readback still
  leaves the original receipt unconfirmed. Never replay a save.

For rollout, compare manual interventions per article, time spent in each stage,
exact receipt rate and remaining failed phases. Validate same-session retention
and actual checkpoint behavior in an isolated offline evaluation before relying
on unattended scheduling. Model availability does not establish editorial quality.

## Source-language choice

Each row uses the `Largest Articles` cell. Only these source languages are
considered, in this tie-break order:

`en`, `fr`, `es` (English, French, Spanish).

The preferred source is the one with the largest character count. The order above
only breaks equal-size ties. Rows with none of those languages in the cell are
marked `unsupported` and skipped; they are not guessed from another column.
Counts depend on the input table and language list; inspect them with `status`
after `init`. After `make backlog`, `status` previews replacement sources for
unattempted pending rows with disallowed languages. `./bin/mgwiki-backlog refresh-sources`
persists these changes and priorities under the queue lock without starting jobs.
`run` also refreshes before selection. Jobs with a disallowed source cannot resume.

## Priority: absent.txt first

`absent.txt` is read on every load and every `init`. Its 133 `QID` entries are
placed ahead of the popular table in file order. All 133 currently also exist in
the popular dataset, so they are prioritized, not duplicated.

The CSV records:

- `priority`: `0` for `absent.txt`, `1` for the popular table.
- `queue_rank`: position inside that priority list.
- `origin`: `absent` or `popular`.

Existing execution state (`running`, `done`, `failed`, `timeout`,
`needs-review`) is preserved. An `unsupported` absent row is promoted to `pending`
with an English source; supported absent rows keep the source chosen from the
popular table. Labels for rows needing this English promotion are
usually exact English Wikipedia titles; redirect labels use
[`data/absent-english-titles.json`](../data/absent-english-titles.json):

```json
{
  "Q25326": "Mollusca",
  "Q5185": "Nematode",
  "Q13217298": "Giza pyramid complex"
}
```

The priority pass runs in memory for `status`, and is persisted by the next `run`
or `init`. This makes the upgrade safe while an older runner process still owns the
dataset lock: that process may rewrite the old schema, and the next invocation
applies the priority columns again.

## Existing-article skip

Before creating a job, the runner performs a read-only guarded check for the
source page's linked Malagasy mainspace article. If both pages share a Wikidata
item and the Malagasy article has more than 30,000 wikitext characters (not
bytes), the row is marked `skipped` and the runner immediately tries the next
pending row. Exactly 30,000 does not trigger a size skip. Skipping creates no
control directory, reader, proposal, sandbox page or article job. Previously
skipped rows are not reopened.

`existing-article --backlog-qid Q…` resolves the source on the assigned wiki,
following redirects to the final mainspace article even if its Wikidata item
differs. Section redirects select the whole article. Direct titles still require
matching items. Missing pages, interwiki targets and disambiguation pages require
review. `qid` identifies the queue row; `source_qid` identifies the final page
when available.
It checks the linked Malagasy page and exact sandbox. The cron-scoped `init`
also checks the selected destination, including when there was no langlink.
For cron only, exact sandbox redirects count as finished without following or
overwriting them. Explicit later edits use `docs/edition-protocol.md` §2.
Check up to 50 Bot-Jagwar revisions per existing title for a translation summary
with source permalink, including moved page history. These dispositions record
the reason and historical revision, never a new receipt. Non-transient preflight
errors require review. The ordinary CLI and other translation jobs keep their
usual snapshot and redirect guards.

## Paired blocked-article recovery

`./bin/mgwiki-backlog blocked-status` lists eligible jobs and recovery round counts
without launching agents. Two overnight passes use the same nonblocking dataset
lock as regular translations. Busy or cooling down: defer to next tick.

1. `unblock` chooses one completed failed/needs-review attempt with a matching
   request, session log, job and deferred memo. Build uses `openai/gpt-6.3-astra#medium`
   and receives bounded excerpts of the memo, next actions and result. It proposes
   a concrete fix as JSON. No automatic tool approval for Build. Only provider
   startup failure permits DeepSeek fallback. Clean final responses go to
   `runs/backlog-control/<job>/repair-N/handoff.json`. A hold stays parked until
   inputs change. Three rounds maximum; untouched jobs first.
2. `resume-unblocked` requires a ready handoff matching the current row, session
   and job-file hashes. `mgwiki-editor` resumes the original session with
   `openai/gpt-6-luna#medium`, verifies and applies the proposed fix, then finishes
   review and normal guarded sandbox publication. See `luna-repair-N.log` in the
   job control directory. No eligible handoff means no launch.

Neither command takes over a running row, a prepared proposal, an unconfirmed
save, or a job without attributable history. Existing timeout/deferred tickets
remain under the ordinary runner. `-model` controls normal translation; paired
commands pin their respective models.

## Recovery on later cron ticks

The runner persists retry tickets in `runs/backlog-control/recovery/<QID>.json`.
The next free tick after a timeout or temporary service deferral prioritizes
eligible work, checking the shared server cooldown first. A preflight failure
retries the read; an interrupted agent resumes the recorded job/session/model
with a new log and attempt record. Each recovery has a fresh four-hour budget.
Temporary failures back off at least 1, 2, then 4 minutes; later server deadlines
win. A busy tick exits without waiting. Three recoveries maximum per interrupted
job, then human review. Only new interruptions with tickets are eligible.
Missing ownership, conflicting source, prepared proposals and any receipt stop
automatic article recovery. Never replay a save. Original artifacts remain.

## Run state

The CSV records `rank`, `qid`, `article`, `priority`, `queue_rank`, `origin`,
`preferred_lang`, `source_title`, `source_chars`, `source_url`, the raw `largest`
cell, `status`, `attempts`, the job directory, receipt, timestamps, last model and
last error.

Statuses:

- `pending`: eligible and not started.
- `running`: claimed by one invocation; a free lock plus an old timestamp is
  treated as a stale crash and moved to `needs-review`.
- `done`: confirmed receipt, or prior translation/sandbox redirect disposition.
- `unsupported`: no preferred source language in the largest-articles cell.
- `failed`: terminal. `timeout` / `deferred`: recover only with a matching ticket.
- `needs-review`: uncertain save, agent-reported block, or stale run. Never
  retried automatically.
- `skipped`: the linked Malagasy article shares the source Wikidata item and has
  more than 30,000 wikitext characters. No job is created; the next pending row
  is tried.

The runner creates `runs/backlog-control/<job>/` for the rendered prompt, request
metadata, OpenCode log and per-attempt result. The article job itself is created
by `python3 -m mgwiki_editor init --job runs/<job>`, because the editor refuses to
initialize an existing directory.

## Prompt and handoff

The per-article prompt template is
[`docs/prompts/backlog-article-prompt.txt`](prompts/backlog-article-prompt.txt).
It authorizes checked sandbox publication only, requires the normal section-by-
section edition protocol, and requires a confirmed receipt before the agent writes
`runs/<job>/backlog-result.json`.

A run is successful only when `runs/<job>/receipt.json` is confirmed. Agent
completion alone is not a save receipt.

## Fallback model

The primary model is tried first. The fallback is used only when the primary
fails before creating the article job directory and the log reports a model,
provider, quota, rate-limit, authentication or capacity problem. Once `init` has
created a job, a failure is recorded for review instead of restarting with another
model, because an uncertain save must never be replayed.

## Cron

The main article job runs five times a day, with DeepSeek Flash primary and
OpenAI Luna as the startup-only fallback. Recovery jobs keep their own settings.

```cron
# >>> mgwiki-backlog (managed) >>>
32 5,8,11,14,17 * * * cd /home/rado/jagwar && mkdir -p runs && PYTHONUTF8=1 PYWIKIBOT_DIR=/home/rado/.pywikibot PATH=/home/rado/.opencode/bin:/usr/local/bin:/usr/bin:/bin ./bin/mgwiki-backlog -model 'deepseek/deepseek-flash' -fallback-model 'openai/gpt-6-luna#medium' -timeout 4h >> runs/backlog-cron.log 2>&1
40 1,21 * * * cd /home/rado/jagwar && mkdir -p runs && PYTHONUTF8=1 PYWIKIBOT_DIR=/home/rado/.pywikibot PATH=/home/rado/.opencode/bin:/usr/local/bin:/usr/bin:/bin ./bin/mgwiki-backlog unblock -fallback-model 'deepseek/deepseek-flash' -timeout 15m >> runs/backlog-unblock.log 2>&1
0 2,22 * * * cd /home/rado/jagwar && mkdir -p runs && PYTHONUTF8=1 PYWIKIBOT_DIR=/home/rado/.pywikibot PATH=/home/rado/.opencode/bin:/usr/local/bin:/usr/bin:/bin ./bin/mgwiki-backlog resume-unblocked -timeout 3h20m >> runs/backlog-resume.log 2>&1
# <<< mgwiki-backlog (managed) <<<
```

A non-blocking lock ensures only one article runs at a time. If a run is still
active at the next slot, the new invocation exits without changing the dataset.
The CSV is replaced atomically; an interrupted write cannot corrupt it.

Monitor with:

```bash
./bin/mgwiki-backlog status
tail -f runs/backlog-cron.log
```

This runner does not write mainspace, move pages, or bypass any proposal,
revision, receipt, cooldown, credential or uncertain-save guard.
