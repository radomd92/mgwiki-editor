package main

import (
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
	for _, expected := range []string{"United States", "Q30", "English", "384909", "backlog-q30-united-states-20261208-a1"} {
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

func TestRunOneEndToEnd(t *testing.T) {
	project := prepareRunProject(t)
	fake := writeFakeOpenCode(t, false)
	t.Setenv("OPENCODE_BIN", fake)
	p := newPaths(project)
	if err := runOne(p, "openai/gpt-6-sol#medium", "deepseek/deepseek-flash", time.Minute); err != nil {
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
|1||1,000||style="text-align:left"|[[d:Q1|Alpha]]||0||0||0||0||[[de:Alpha|de:100,000]]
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
	if err := runOne(p, "openai/gpt-6-sol#medium", "deepseek/deepseek-flash", time.Minute); err != nil {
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
	if err := runOne(p, "openai/gpt-6-sol#medium", "deepseek/deepseek-flash", time.Minute); err != nil {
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
	if err := runOne(p, "openai/gpt-6-sol#medium", "deepseek/deepseek-flash", time.Minute); err != nil {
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
