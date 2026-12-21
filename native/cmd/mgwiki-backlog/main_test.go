package main

import (
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"mgwiki-editor/native/internal/backlog"
)

func TestPromptTemplateRenders(t *testing.T) {
	path := filepath.Join("..", "..", "..", "docs", "prompts", "backlog-article-prompt.txt")
	text, err := renderPrompt(path, promptData{
		Article:     "United States",
		QID:         "Q30",
		Lang:        "en",
		LangName:    "English",
		SourceTitle: "United States",
		SourceURL:   "https://en.wikipedia.org/wiki/United_States",
		SourceChars: 384909,
		JobDir:      "runs/backlog-q30-united-states-20261208-a1",
		Date:        "2026-12-08",
	})
	if err != nil {
		t.Fatal(err)
	}
	for _, expected := range []string{
		"United States", "Q30", "English", "384909", "backlog-q30-united-states-20261208-a1",
		"Mpikambana:Bot-Jagwar/<Malagasy article title>",
		"faithful literal or descriptive Malagasy title",
		"pinned mainspace and sandbox snapshots to check for collisions",
	} {
		if !strings.Contains(text, expected) {
			t.Fatalf("rendered prompt missing %q", expected)
		}
	}
	if strings.Contains(text, "{{.") {
		t.Fatal("rendered prompt still contains template actions")
	}
}

func TestEvaluateConfirmedReceipt(t *testing.T) {
	directory := t.TempDir()
	if err := os.WriteFile(filepath.Join(directory, "receipt.json"), []byte(`{"status":"confirmed","revision_id":123}`), 0o644); err != nil {
		t.Fatal(err)
	}
	status, receiptPath, revision, message := evaluate(directory, runResult{})
	if status != backlog.StatusDone || revision != 123 || message != "" {
		t.Fatalf("evaluate = %q/%d/%q", status, revision, message)
	}
	if receiptPath != filepath.Join(directory, "receipt.json") {
		t.Fatalf("receipt = %q", receiptPath)
	}
}

func TestEvaluateUnconfirmedReceiptNeedsReview(t *testing.T) {
	directory := t.TempDir()
	if err := os.WriteFile(filepath.Join(directory, "receipt.json"), []byte(`{"status":"uncertain","revision_id":123}`), 0o644); err != nil {
		t.Fatal(err)
	}
	status, _, _, message := evaluate(directory, runResult{})
	if status != backlog.StatusNeedsReview || !strings.Contains(message, "uncertain") {
		t.Fatalf("evaluate = %q/%q", status, message)
	}
}

func TestEvaluateTimeoutWithoutJob(t *testing.T) {
	status, _, _, message := evaluate("", runResult{TimedOut: true, Duration: time.Minute})
	if status != backlog.StatusTimeout || message == "" {
		t.Fatalf("evaluate = %q/%q", status, message)
	}
}

func TestFallbackEligibleOnlyBeforeJobStarts(t *testing.T) {
	directory := t.TempDir()
	logPath := filepath.Join(directory, "opencode.log")
	if err := os.WriteFile(logPath, []byte("provider error: rate limit exceeded"), 0o644); err != nil {
		t.Fatal(err)
	}
	outcome := attemptOutcome{Run: runResult{Started: time.Now(), LogPath: logPath}}
	if !fallbackEligible(outcome, 3*time.Hour) {
		t.Fatal("expected fallback for a provider failure before job initialization")
	}
	outcome.JobDir = filepath.Join(directory, "job")
	if fallbackEligible(outcome, 3*time.Hour) {
		t.Fatal("must not restart after job initialization because save state may be uncertain")
	}
	outcome.JobDir = ""
	outcome.Run.TimedOut = true
	if fallbackEligible(outcome, 3*time.Hour) {
		t.Fatal("must not retry a timed-out attempt")
	}
	outcome.Run.TimedOut = false
	outcome.Run.Started = time.Now().Add(-31 * time.Minute)
	if fallbackEligible(outcome, 3*time.Hour) {
		t.Fatal("must not retry an old attempt")
	}
}

func TestReadTailIsBounded(t *testing.T) {
	directory := t.TempDir()
	path := filepath.Join(directory, "log")
	if err := os.WriteFile(path, []byte("0123456789"), 0o644); err != nil {
		t.Fatal(err)
	}
	if got := readTail(path, 4); got != "6789" {
		t.Fatalf("readTail = %q, want 6789", got)
	}
}

func TestProviderFailureReason(t *testing.T) {
	cases := []struct {
		name, log, want string
	}{
		{"plain error", "provider error: rate limit exceeded\nshutdown complete\n", "rate limit exceeded"},
		{"structured error", `{"type":"error","error":{"name":"APIError","data":{"message":"quota exceeded","statusCode":429}}}`, "quota exceeded"},
		{"tool policy text", `{"type":"tool_use","part":{"state":{"output":"scripts obey rate-limit rules; preserve quotations"}}}`, ""},
		{"model prose", `{"type":"text","part":{"text":"Provider unavailable is only an example"}}`, ""},
		{"work before error", "{\"type\":\"tool_use\"}\n{\"type\":\"error\",\"error\":{\"message\":\"quota exceeded\"}}", ""},
		{"work after diagnostic", "provider error: rate limit exceeded\n{\"type\":\"tool_use\"}", ""},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			path := filepath.Join(t.TempDir(), "opencode.log")
			if err := os.WriteFile(path, []byte(tc.log), 0o644); err != nil {
				t.Fatal(err)
			}
			got := providerFailureReason(path)
			if (tc.want == "" && got != "") || (tc.want != "" && !strings.Contains(got, tc.want)) {
				t.Fatalf("reason = %q, want %q", got, tc.want)
			}
			outcome := attemptOutcome{Run: runResult{Started: time.Now(), LogPath: path}}
			if fallbackEligible(outcome, time.Hour) != (tc.want != "") {
				t.Fatal("fallback eligibility disagrees with provider evidence")
			}
		})
	}
}

func TestRunOneEndToEnd(t *testing.T) {
	project := prepareRunProject(t)
	fake := writeFakeOpenCode(t, false)
	t.Setenv("OPENCODE_BIN", fake)
	p := newPaths(project)
	if err := runOneWithChecker(p, "openai/gpt-6-sol#medium", "deepseek/deepseek-flash", time.Minute, noExistingCheck); err != nil {
		t.Fatal(err)
	}
	entries, err := backlog.LoadCSV(p.dataset)
	if err != nil {
		t.Fatal(err)
	}
	if len(entries) != 1 {
		t.Fatalf("got %d rows", len(entries))
	}
	entry := entries[0]
	if entry.Status != backlog.StatusDone {
		t.Fatalf("status = %q, want done (%s)", entry.Status, entry.LastError)
	}
	if entry.Attempts != 1 || entry.LastModel != "openai/gpt-6-sol#medium" {
		t.Fatalf("attempt/model = %d/%q", entry.Attempts, entry.LastModel)
	}
	if entry.Receipt == "" {
		t.Fatal("receipt path missing")
	}
	if _, err := os.Stat(filepath.Join(project, filepath.FromSlash(entry.Receipt))); err != nil {
		t.Fatalf("receipt file: %v", err)
	}
	if next := backlog.Next(entries); next != nil {
		t.Fatalf("next = %#v, want nil", next)
	}
}

func TestRunOneUsesAbsentEnglishSource(t *testing.T) {
	project := prepareRunProject(t)
	wiki := `{|class="wikitable sortable"
|-
|1||1,000||style="text-align:left"|[[d:Q1|Alpha]]||0||0||0||0||[[zh:Alpha|zh:100,000]]
|}
`
	if err := os.WriteFile(filepath.Join(project, wikiName), []byte(wiki), 0o644); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(project, absentName), []byte("#[[d:Q1|Alpha]]\n"), 0o644); err != nil {
		t.Fatal(err)
	}
	fake := writeFakeOpenCode(t, false)
	t.Setenv("OPENCODE_BIN", fake)
	p := newPaths(project)
	if err := runOneWithChecker(p, "openai/gpt-6-sol#medium", "deepseek/deepseek-flash", time.Minute, noExistingCheck); err != nil {
		t.Fatal(err)
	}
	entries, err := backlog.LoadCSV(p.dataset)
	if err != nil {
		t.Fatal(err)
	}
	entry := entries[0]
	if entry.Status != backlog.StatusDone || entry.Origin != "absent" || entry.Priority != 0 {
		t.Fatalf("absent priority/status not applied: %#v", entry)
	}
	if entry.PreferredLang != "en" || entry.SourceTitle != "Alpha" {
		t.Fatalf("absent English source not filled: %#v", entry)
	}
}

func TestRunOneFallsBackBeforeJobStarts(t *testing.T) {
	project := prepareRunProject(t)
	fake := writeFakeOpenCode(t, true)
	t.Setenv("OPENCODE_BIN", fake)
	p := newPaths(project)
	if err := runOneWithChecker(p, "openai/gpt-6-sol#medium", "deepseek/deepseek-flash", time.Minute, noExistingCheck); err != nil {
		t.Fatal(err)
	}
	entries, err := backlog.LoadCSV(p.dataset)
	if err != nil {
		t.Fatal(err)
	}
	entry := entries[0]
	if entry.Status != backlog.StatusDone {
		t.Fatalf("status = %q, want done (%s)", entry.Status, entry.LastError)
	}
	if entry.Attempts != 2 {
		t.Fatalf("attempts = %d, want 2", entry.Attempts)
	}
	if entry.LastModel != "deepseek/deepseek-flash" {
		t.Fatalf("last model = %q", entry.LastModel)
	}
	records, err := filepath.Glob(filepath.Join(p.runs, "backlog-control", "*", "attempt-1.json"))
	if err != nil || len(records) != 1 {
		t.Fatalf("primary attempt records = %v, error = %v", records, err)
	}
	var record struct {
		Reason string `json:"provider_failure_reason"`
	}
	if err := readJSON(records[0], &record); err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(record.Reason, "rate limit") {
		t.Fatalf("primary failure reason missing: %q", record.Reason)
	}
}

func TestRunOneFailureDoesNotRetryAfterJobStarts(t *testing.T) {
	project := prepareRunProject(t)
	fake := writeFakeOpenCode(t, false)
	body := `#!/bin/sh
prompt=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --model|--title) shift 2 ;;
    --agent|--format) shift 2 ;;
    *) prompt="$1"; shift ;;
  esac
done
jobdir=$(printf '%s\n' "$prompt" | sed -n 's/^Job directory: //p' | head -1)
mkdir -p "$jobdir"
created=$(date -u +%Y-%m-%dT%H:%M:%SZ)
printf '{"created_at":"%s","source":{"language":"en","requested_title":"Alpha"}}\n' "$created" > "$jobdir/job.json"
echo "provider error: rate limit exceeded" >&2
exit 3
`
	if err := os.WriteFile(fake, []byte(body), 0o755); err != nil {
		t.Fatal(err)
	}
	t.Setenv("OPENCODE_BIN", fake)
	p := newPaths(project)
	if err := runOneWithChecker(p, "openai/gpt-6-sol#medium", "deepseek/deepseek-flash", time.Minute, noExistingCheck); err != nil {
		t.Fatal(err)
	}
	entries, err := backlog.LoadCSV(p.dataset)
	if err != nil {
		t.Fatal(err)
	}
	entry := entries[0]
	if entry.Status != backlog.StatusFailed {
		t.Fatalf("status = %q, want failed", entry.Status)
	}
	if entry.Attempts != 1 {
		t.Fatalf("attempts = %d, want 1 (no fallback after job start)", entry.Attempts)
	}
	if !strings.Contains(entry.LastError, "rate limit") {
		t.Fatalf("last error = %q", entry.LastError)
	}
}

func TestRunOneSkipsLargeExistingArticles(t *testing.T) {
	project := prepareRunProject(t)
	wiki := `{|class="wikitable sortable"
|-
|1||1,000||style="text-align:left"|[[d:Q1|Alpha]]||0||0||0||0||[[en:Alpha|en:100,000]]
|-
|2||900||style="text-align:left"|[[d:Q2|Beta]]||0||0||0||0||[[en:Beta|en:90,000]]
|-
|3||800||style="text-align:left"|[[d:Q3|Gamma]]||0||0||0||0||[[en:Gamma|en:80,000]]
|}
`
	if err := os.WriteFile(filepath.Join(project, wikiName), []byte(wiki), 0o644); err != nil {
		t.Fatal(err)
	}
	fake := writeFakeOpenCode(t, false)
	t.Setenv("OPENCODE_BIN", fake)
	p := newPaths(project)
	check := func(_ paths, entry backlog.Entry) (existingStatus, error) {
		switch entry.QID {
		case "Q1":
			return existingStatus{TargetTitle: "Alfa", SourceQID: "Q1", TargetQID: "Q1", Exists: true, Chars: 30_001}, nil
		case "Q2":
			// A resolved redirect can have a different item from the queue row.
			return existingStatus{TargetTitle: "Beta", SourceQID: "Q20", TargetQID: "Q20", Exists: true, Chars: 50_000}, nil
		default:
			return existingStatus{}, nil
		}
	}
	if err := runOneWithChecker(p, "openai/gpt-6-sol#medium", "deepseek/deepseek-flash", time.Minute, check); err != nil {
		t.Fatal(err)
	}
	entries, err := backlog.LoadCSV(p.dataset)
	if err != nil {
		t.Fatal(err)
	}
	if len(entries) != 3 {
		t.Fatalf("got %d rows", len(entries))
	}
	for index, qid := range []string{"Q1", "Q2"} {
		entry := entries[index]
		if entry.QID != qid || entry.Status != backlog.StatusSkipped {
			t.Fatalf("entry %d = %#v, want skipped %s", index, entry, qid)
		}
		if entry.Attempts != 0 || entry.Job != "" {
			t.Fatalf("skipped entry created work: %#v", entry)
		}
		if !strings.Contains(entry.LastError, "chars") {
			t.Fatalf("skip reason missing size: %q", entry.LastError)
		}
	}
	entry := entries[2]
	if entry.QID != "Q3" || entry.Status != backlog.StatusDone || entry.Attempts != 1 {
		t.Fatalf("third entry = %#v, want done Q3", entry)
	}
}

func TestExistingArticleSizeSkipRequiresMatchingItemAndMoreThan30k(t *testing.T) {
	tests := []struct {
		name                 string
		sourceQID, targetQID string
		exists               bool
		chars                int
	}{
		{"at threshold", "Q1", "Q1", true, 30_000},
		{"below threshold", "Q1", "Q1", true, 25_000},
		{"no source item", "", "Q1", true, 30_001},
		{"no target item", "Q1", "", true, 30_001},
		{"different item", "Q1", "Q2", true, 30_001},
		{"invalid item", "Q0", "Q0", true, 30_001},
		{"missing article", "Q1", "Q1", false, 0},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			entries := []backlog.Entry{{QID: "Q1", PreferredLang: "en", Status: backlog.StatusPending}}
			next, err := selectEntry(newPaths(t.TempDir()), entries, func(paths, backlog.Entry) (existingStatus, error) {
				return existingStatus{
					TargetTitle: "Alfa", SourceQID: tt.sourceQID, TargetQID: tt.targetQID,
					Exists: tt.exists, Chars: tt.chars,
				}, nil
			})
			if err != nil || next != &entries[0] || entries[0].Status != backlog.StatusPending {
				t.Fatalf("expected article to remain eligible: next=%#v entry=%#v err=%v", next, entries[0], err)
			}
		})
	}
}

func TestRunOneContinuesWhenExistingCheckFails(t *testing.T) {
	project := prepareRunProject(t)
	fake := writeFakeOpenCode(t, false)
	t.Setenv("OPENCODE_BIN", fake)
	p := newPaths(project)
	check := func(_ paths, _ backlog.Entry) (existingStatus, error) {
		return existingStatus{}, errors.New("temporary read failure")
	}
	if err := runOneWithChecker(p, "openai/gpt-6-sol#medium", "deepseek/deepseek-flash", time.Minute, check); err != nil {
		t.Fatal(err)
	}
	entries, err := backlog.LoadCSV(p.dataset)
	if err != nil {
		t.Fatal(err)
	}
	if entries[0].Status != backlog.StatusDone || entries[0].Attempts != 1 {
		t.Fatalf("check failure blocked the article: %#v", entries[0])
	}
}

func TestCheckExistingArticleReadsGuardedOutput(t *testing.T) {
	directory := t.TempDir()
	fakePython := filepath.Join(directory, "python3")
	script := `#!/bin/sh
out=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --output) out="$2"; shift 2 ;;
    *) shift ;;
  esac
done
printf '{"exists":true,"chars":30001,"source_qid":"Q1","target_qid":"Q1","target_title":"Rano"}\n' > "$out"
`
	if err := os.WriteFile(fakePython, []byte(script), 0o755); err != nil {
		t.Fatal(err)
	}
	t.Setenv("PATH", directory+string(os.PathListSeparator)+os.Getenv("PATH"))
	project := t.TempDir()
	status, err := checkExistingArticle(newPaths(project), backlog.Entry{
		QID: "Q1", PreferredLang: "en", SourceTitle: "Water",
	})
	if err != nil {
		t.Fatal(err)
	}
	if !status.Exists || status.Chars != 30_001 || status.TargetTitle != "Rano" || status.SourceQID != "Q1" || status.TargetQID != "Q1" {
		t.Fatalf("status = %#v", status)
	}
}

func noExistingCheck(paths, backlog.Entry) (existingStatus, error) {
	return existingStatus{}, nil
}

func prepareRunProject(t *testing.T) string {
	t.Helper()
	project := t.TempDir()
	wiki := `{|class="wikitable sortable"
|-
|1||1,000||style="text-align:left"|[[d:Q1|Alpha]]||0||0||0||0||[[en:Alpha|en:100,000]] -- [[fr:Alpha|fr:90,000]]
|}
`
	if err := os.WriteFile(filepath.Join(project, wikiName), []byte(wiki), 0o644); err != nil {
		t.Fatal(err)
	}
	prompt, err := os.ReadFile(filepath.Join("..", "..", "..", "docs", "prompts", "backlog-article-prompt.txt"))
	if err != nil {
		t.Fatal(err)
	}
	promptPath := filepath.Join(project, "docs", "prompts", "backlog-article-prompt.txt")
	if err := os.MkdirAll(filepath.Dir(promptPath), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(promptPath, prompt, 0o644); err != nil {
		t.Fatal(err)
	}
	return project
}

func writeFakeOpenCode(t *testing.T, failPrimary bool) string {
	t.Helper()
	path := filepath.Join(t.TempDir(), "opencode")
	fail := "false"
	if failPrimary {
		fail = "true"
	}
	script := `#!/bin/sh
model=""
prompt=""
while [ "$#" -gt 0 ]; do
  case "$1" in
    --model) model="$2"; shift 2 ;;
    --title) shift 2 ;;
    --agent|--format) shift 2 ;;
    *) prompt="$1"; shift ;;
  esac
done
if [ "$model" = "openai/gpt-6-sol#medium" ] && [ "` + fail + `" = "true" ]; then
  echo "provider error: rate limit exceeded" >&2
  exit 3
fi
jobdir=$(printf '%s\n' "$prompt" | sed -n 's/^Job directory: //p' | head -1)
mkdir -p "$jobdir"
created=$(date -u +%Y-%m-%dT%H:%M:%SZ)
printf '{"created_at":"%s","source":{"language":"en","requested_title":"Alpha"}}\n' "$created" > "$jobdir/job.json"
printf '{"status":"confirmed","revision_id":321}\n' > "$jobdir/receipt.json"
echo '{"session_id":"ses_test"}'
exit 0
`
	if err := os.WriteFile(path, []byte(script), 0o755); err != nil {
		t.Fatal(err)
	}
	return path
}
