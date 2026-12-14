package main

import (
	"errors"
	"os"
	"path/filepath"
	"syscall"
	"testing"
	"time"

	"mgwiki-editor/native/internal/backlog"
)

func TestCronRecovery(t *testing.T) {
	for _, mode := range []string{"timeout", "temporary", "receipt", "wrong-source", "blocked", "redirect"} {
		t.Run(mode, func(t *testing.T) {
			p := newPaths(prepareRunProject(t))
			fake := filepath.Join(p.project, "fake")
			const script = `#!/bin/sh
set -eu
echo '{"type":"step_start","sessionID":"ses_owner"}'
case "$*" in
  *'--session ses_owner'*)
    test -f "$MGWIKI_BACKLOG_JOB/job.json"
    echo '{"status":"confirmed","revision_id":42}' > "$MGWIKI_BACKLOG_JOB/receipt.json"
    exit 0 ;;
esac
control=runs/backlog-control/$(basename "$MGWIKI_BACKLOG_JOB")
if [ "$MODE" = redirect ]; then
  echo '{"finished":"sandbox-redirect","target_title":"Alfa","evidence":51}' > "$control/$MGWIKI_BACKLOG_SIGNAL"
  exit 0
fi
mkdir -p "$MGWIKI_BACKLOG_JOB"
echo '{"source":{"language":"en","title":"Alpha"},"destination":"Mpikambana:Bot-Jagwar/Alfa"}' > "$MGWIKI_BACKLOG_JOB/job.json"
if [ "$MODE" = timeout ]; then exec cat "$FIFO"; fi
echo '{"temporary":true}' > "$control/$MGWIKI_BACKLOG_SIGNAL"
if [ "$MODE" = blocked ]; then echo '{"status":"blocked","notes":"meaning"}' > "$MGWIKI_BACKLOG_JOB/backlog-result.json"; fi
`
			if err := os.WriteFile(fake, []byte(script), 0755); err != nil {
				t.Fatal(err)
			}
			t.Setenv("OPENCODE_BIN", fake)
			t.Setenv("MODE", mode)
			t.Setenv("XDG_STATE_HOME", p.project)
			timeout := time.Minute
			if mode == "timeout" {
				fifo := filepath.Join(p.project, "block")
				if err := syscall.Mkfifo(fifo, 0600); err != nil {
					t.Fatal(err)
				}
				t.Setenv("FIFO", fifo)
				timeout = 500 * time.Millisecond
			}
			run := func(d time.Duration) backlog.Entry {
				if err := runOneWithChecker(p, lunaLow, "", d, noExistingCheck); err != nil {
					t.Fatal(err)
				}
				rows, err := backlog.LoadCSV(p.dataset)
				if err != nil {
					t.Fatal(err)
				}
				return rows[0]
			}
			first := run(timeout)
			if mode == "redirect" {
				if first.Status != backlog.StatusDone || first.Receipt != "" {
					t.Fatal(first)
				}
				return
			}
			if mode == "blocked" {
				if first.Status != backlog.StatusNeedsReview || fileExists(ticketPath(p, &first)) {
					t.Fatal(first)
				}
				return
			}
			var r ticket
			if err := readJSON(ticketPath(p, &first), &r); err != nil {
				t.Fatal(err)
			}
			if mode == "timeout" {
				if first.Status != backlog.StatusTimeout {
					t.Fatal(first)
				}
			} else {
				if first.Status != backlog.StatusDeferred || run(time.Minute).Attempts != 1 {
					t.Fatal(first)
				}
				r.After = time.Now().Add(-time.Second)
				if err := schedule(p, &first, r); err != nil {
					t.Fatal(err)
				}
			}
			if mode == "receipt" || mode == "wrong-source" {
				name := "receipt.json"
				if mode == "wrong-source" {
					name = "job.json"
				}
				if err := os.WriteFile(filepath.Join(p.project, first.Job, name), []byte(`{"status":"unconfirmed"}`), 0644); err != nil {
					t.Fatal(err)
				}
				if row := run(time.Minute); row.Status != backlog.StatusNeedsReview || row.Attempts != 1 {
					t.Fatal(row)
				}
				return
			}
			second := run(time.Minute)
			if second.Job != first.Job || second.Attempts != 2 || second.Status != backlog.StatusDone || second.Receipt == "" {
				t.Fatal(second)
			}
		})
	}
}

func TestPreflightDispositions(t *testing.T) {
	p := newPaths(prepareRunProject(t))
	entries, err := loadOrInit(p)
	if err != nil {
		t.Fatal(err)
	}
	for _, reason := range []string{"sandbox-redirect", "prior-translation"} {
		entries[0].Status = backlog.StatusPending
		next, err := selectEntry(p, entries, func(paths, backlog.Entry) (existingStatus, error) {
			return existingStatus{QID: "Q1", SourceLanguage: "en", SourceTitle: "Resolved Alpha", Finished: reason, Evidence: 42}, nil
		})
		if err != nil || next != nil || entries[0].Status != backlog.StatusDone || entries[0].Attempts != 0 || entries[0].SourceTitle != "Resolved Alpha" {
			t.Fatalf("%v: %v", entries, err)
		}
	}
}

func TestReadOnlyPreflightBackoff(t *testing.T) {
	p := newPaths(prepareRunProject(t))
	t.Setenv("XDG_STATE_HOME", p.project)
	entries, err := loadOrInit(p)
	if err != nil {
		t.Fatal(err)
	}
	gate := filepath.Join(p.project, "mgwiki-editor", "wikimedia-requests.json")
	if err := os.MkdirAll(filepath.Dir(gate), 0755); err != nil {
		t.Fatal(err)
	}
	deadline := time.Now().Add(2 * time.Hour).Unix()
	check := func(paths, backlog.Entry) (existingStatus, error) {
		if err := writeJSON(gate, map[string]int64{"cooldown_until": deadline}); err != nil {
			t.Fatal(err)
		}
		return existingStatus{}, &probeError{errors.New("429"), true}
	}
	if next, err := selectEntry(p, entries, check); err != nil || next != nil {
		t.Fatalf("%v, %v", next, err)
	}
	var r ticket
	if err := readJSON(ticketPath(p, &entries[0]), &r); err != nil {
		t.Fatal(err)
	}
	if entries[0].Status != backlog.StatusDeferred || r.After.Unix() < deadline || entries[0].Attempts != 0 {
		t.Fatal(entries, r)
	}
	if handled, err := resumeDue(p, entries, time.Minute); !handled || err != nil {
		t.Fatal(handled, err)
	}
	if err := os.Remove(gate); err != nil {
		t.Fatal(err)
	}
	r.After = time.Now().Add(-time.Minute)
	if err := schedule(p, &entries[0], r); err != nil {
		t.Fatal(err)
	}
	if handled, err := resumeDue(p, entries, time.Minute); handled || err != nil || entries[0].Status != backlog.StatusPending {
		t.Fatal(entries, err)
	}
}
