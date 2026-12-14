package main

import (
	"os"
	"path/filepath"
	"testing"
	"time"

	"mgwiki-editor/native/internal/backlog"
)

func TestLunaMilestones(t *testing.T) {
	for _, stop := range []string{"", "repair", "stale-repair", "receipt", "proposal", "blocked", "missing-section", "failed-audit", "wrong-source", "wrong-session", "no-progress", "tool-output"} {
		t.Run(stop, func(t *testing.T) {
			p := newPaths(prepareRunProject(t))
			fake := filepath.Join(p.project, "fake")
			const script = `#!/bin/sh
set -eu
session=''
while [ "$#" -gt 0 ]; do
  case "$1" in
    --session) session="$2"; shift 2 ;;
    --model) test "$2" = openai/gpt-6-luna#low; shift 2 ;;
    *) prompt="$1"; shift ;;
  esac
done
echo call >> calls
id=ses_owner
kind=text
if [ -z "$session" ]; then
  job=$(echo "$prompt" | sed -n 's/^Job directory: //p' | head -1)
  mkdir -p "$job/sections/00"
  echo "$job" > jobpath
  echo '{"source":{"language":"en","title":"Alpha"},"destination":"Mpikambana:Bot-Jagwar/Alfa"}' > "$job/job.json"
  echo '[{"directory":"sections/00"}]' > "$job/section-plan.json"
  echo plan > "$job/next-actions.md"
  step=planned
  case "$STOP" in
    receipt) echo '{"status":"unconfirmed"}' > "$job/receipt.json" ;;
    proposal) touch "$job/proposal.json" ;;
    blocked) echo '{"status":"blocked"}' > "$job/backlog-result.json" ;;
    wrong-source) sed -i s/Alpha/Beta/ "$job/job.json" ;;
    tool-output) kind=tool_use ;;
  esac
else
  test "$session" = ses_owner
  job=$(cat jobpath)
  if [ "${STOP#*repair}" = '' ] && [ -n "$STOP" ] && [ ! -e "$job/unit-check.json" ]; then
    step=repair-units
    echo '{"units":[{"id":"123456789abc-1","text":"Hello"}]}' > "$job/sections/00/units.json"
    echo partial > "$job/sections/00/section.wiki"
    units=$(sha256sum "$job/sections/00/units.json" | cut -d' ' -f1)
    response=$(sha256sum "$job/sections/00/section.wiki" | cut -d' ' -f1)
    echo '[{"id":"00","directory":"sections/00","unit_reader":{"sha256":"'$units'"}}]' > "$job/section-plan.json"
    echo '{"retry_count":1,"sections":[{"section":"00","retry":{"123456789abc-1":["missing"]},"response_sha256":"'$response'"}]}' > "$job/unit-check.json"
    if [ "$STOP" = stale-repair ]; then echo stale >> "$job/sections/00/section.wiki"; fi
  elif [ ! -e "$job/draft.wiki" ]; then
    echo assembled > "$job/draft.wiki"
    if [ "$STOP" != missing-section ]; then cp "$job/draft.wiki" "$job/sections/00/section.wiki"; fi
    step=assembled
    if [ "$STOP" = wrong-session ]; then id=ses_stranger; fi
    if [ "$STOP" = no-progress ]; then step=planned; fi
  elif [ ! -e "$job/offline-audit.json" ]; then
    failures='[]'
    if [ "$STOP" = failed-audit ]; then failures='["validate"]'; fi
    echo '{"draft":"draft.wiki","checks":[{}],"failed_checks":'"$failures"'}' > "$job/offline-audit.json"
    step=audited
  else
    echo '{"status":"confirmed","revision_id":321}' > "$job/receipt.json"
    exit 0
  fi
fi
echo "{\"type\":\"$kind\",\"sessionID\":\"$id\",\"part\":{\"text\":\"CHECKPOINT $step\"}}"
echo "{\"type\":\"step_finish\",\"sessionID\":\"$id\",\"part\":{\"reason\":\"stop\"}}"
`
			if err := os.WriteFile(fake, []byte(script), 0755); err != nil {
				t.Fatal(err)
			}
			t.Setenv("STOP", stop)
			t.Setenv("OPENCODE_BIN", fake)
			if err := runOneWithChecker(p, lunaLow, "", time.Minute, noExistingCheck); err != nil {
				t.Fatal(err)
			}
			entries, err := backlog.LoadCSV(p.dataset)
			if err != nil || len(entries) != 1 || entries[0].Attempts != 1 || (entries[0].Status == backlog.StatusDone) != (stop == "" || stop == "repair") {
				t.Fatalf("unexpected result %v: %v", entries, err)
			}
			want := 1
			switch stop {
			case "":
				want = 4
			case "repair":
				want = 5
			case "missing-section", "wrong-session", "no-progress", "stale-repair":
				want = 2
			case "failed-audit":
				want = 3
			}
			if got := readHead(filepath.Join(p.project, "calls"), 1024); len(got) != want*len("call\n") {
				t.Fatalf("got %q; want %d calls", got, want)
			}
		})
	}
}
