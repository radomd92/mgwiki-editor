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
| `-timeout` | `3h` |

## Source-language choice

Each row uses the `Largest Articles` cell. Only these source languages are
considered, in this tie-break order:

`en`, `fr`, `es`, `pt`, `zh`, `ko`, `ja`, `ar`.

The preferred source is the one with the largest character count. The order above
only breaks equal-size ties. Rows with none of those languages in the cell are
marked `unsupported` and skipped; they are not guessed from another column. The
current table produces 942 usable rows and 58 unsupported rows.

## Run state

The CSV records `rank`, `qid`, `article`, `preferred_lang`, `source_title`,
`source_chars`, `source_url`, the raw `largest` cell, `status`, `attempts`, the
job directory, receipt, timestamps, last model and last error.

Statuses:

- `pending`: eligible and not started.
- `running`: claimed by one invocation; a free lock plus an old timestamp is
  treated as a stale crash and moved to `needs-review`.
- `done`: `receipt.json` has `status=confirmed` and a revision ID.
- `unsupported`: no preferred source language in the largest-articles cell.
- `failed` / `timeout`: terminal for automation; inspect the job before manually
  resetting to `pending`. No automatic retry.
- `needs-review`: uncertain save, agent-reported block, or stale run. Never
  retried automatically.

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

The installed block runs four times a day:

```cron
# >>> mgwiki-backlog (managed) >>>
0 */6 * * * cd /home/rado/jagwar && mkdir -p runs && PYWIKIBOT_DIR=/home/rado/.pywikibot PATH=/home/rado/.opencode/bin:/usr/local/bin:/usr/bin:/bin ./bin/mgwiki-backlog -model 'openai/gpt-6-sol#medium' -fallback-model 'deepseek/deepseek-flash' -timeout 3h >> runs/backlog-cron.log 2>&1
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
