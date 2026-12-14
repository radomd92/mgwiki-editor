package main

import (
	"os"
	"path/filepath"
	"testing"
	"time"

	"mgwiki-editor/native/internal/backlog"
)

func TestPairedRecovery(t *testing.T) {
	for _, mode := range []string{"ready", "hold", "fallback", "changed", "receipt", "proposal", "interrupted", "mixed", "tool", "busy"} {
		t.Run(mode, func(t *testing.T) {
			p := newPaths(prepareRunProject(t))
			t.Setenv("XDG_STATE_HOME", p.project)
			t.Setenv("MODE", mode)
			fake := filepath.Join(p.project, "fake")
			const script = `#!/bin/sh
set -eu
case "$*" in
 *'--agent build'*)
 case "$*" in
 *'--auto'*) exit 12;;
 *'openai/gpt-6.3-astra#medium'*) if [ "$MODE" = fallback ]; then echo '{"type":"error","error":"model unavailable"}'; exit 1; fi;;
 *'deepseek/deepseek-flash'*) test "$MODE" = fallback;;
 *) exit 13;; esac
 echo '{"type":"step_start","sessionID":"ses_build"}'
 if [ "$MODE" = tool ]; then echo '{"type":"tool_use","sessionID":"ses_build"}'; fi
 status=ready
 if [ "$MODE" = hold ]; then status=hold; fi
 echo '{"type":"text","sessionID":"ses_build","part":{"text":"{\"status\":\"'$status'\",\"fix\":\"correct the anchor in section 2\"}"}}'
 if [ "$MODE" = interrupted ]; then exit 0; fi
 owner=ses_build
 if [ "$MODE" = mixed ]; then owner=ses_other; fi
 echo '{"type":"step_finish","sessionID":"'$owner'","part":{"reason":"stop"}}';;
 *'--agent mgwiki-editor --model openai/gpt-6-luna#medium'*'--session ses_initial'*)
 echo '{"type":"step_start","sessionID":"ses_initial"}'
 echo '{"status":"confirmed","revision_id":17}' > "$MGWIKI_BACKLOG_JOB/receipt.json";;
 *) mkdir -p "$MGWIKI_BACKLOG_JOB"
 echo '{"type":"step_start","sessionID":"ses_initial"}'
 echo '{"source":{"language":"en","title":"Alpha"}}' > "$MGWIKI_BACKLOG_JOB/job.json"
 echo blocked > "$MGWIKI_BACKLOG_JOB/deferred-issues.md"
 echo '{"status":"blocked"}' > "$MGWIKI_BACKLOG_JOB/backlog-result.json";;
esac`
			if err := os.WriteFile(fake, []byte(script), 0755); err != nil {
				t.Fatal(err)
			}
			t.Setenv("OPENCODE_BIN", fake)
			if err := runOneWithChecker(p, lunaMedium, "", time.Minute, noExistingCheck); err != nil {
				t.Fatal(err)
			}
			recover := func(cmd string) error { return recoverBlocked(p, cmd, "deepseek/deepseek-flash", time.Minute) }
			if err := recover("resume-unblocked"); err != nil {
				t.Fatal(err)
			}
			rows, err := backlog.LoadCSV(p.dataset)
			if err != nil {
				t.Fatal(err)
			}
			e := rows[0]
			if e.Attempts != 1 || e.Status != backlog.StatusNeedsReview {
				t.Fatal(e)
			}
			if mode == "busy" {
				unlock, err := lockFile(filepath.Join(filepath.Dir(p.dataset), ".lock"))
				if err != nil {
					t.Fatal(err)
				}
				defer unlock()
			}
			err = recover("unblock")
			if (err != nil) != (mode == "mixed" || mode == "interrupted" || mode == "tool") {
				t.Fatal(err)
			}
			if name := map[string]string{"changed": "draft.wiki", "receipt": "receipt.json", "proposal": "proposal.json"}[mode]; name != "" {
				if err := os.WriteFile(filepath.Join(p.project, e.Job, name), nil, 0600); err != nil {
					t.Fatal(err)
				}
			}
			for i := 0; i < 2; i++ {
				if err := recover("resume-unblocked"); err != nil {
					t.Fatal(err)
				}
			}
			rows, err = backlog.LoadCSV(p.dataset)
			if err != nil {
				t.Fatal(err)
			}
			e = rows[0]
			if mode == "ready" || mode == "fallback" {
				if e.Attempts != 2 || e.Status != backlog.StatusDone || e.LastModel != lunaMedium || e.Receipt == "" {
					t.Fatal(e)
				}
			} else if e.Attempts != 1 {
				t.Fatal(e)
			}
		})
	}
}
