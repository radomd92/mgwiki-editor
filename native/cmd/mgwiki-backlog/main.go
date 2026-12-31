// mgwiki-backlog runs one autonomous mgwiki-editor article per invocation and
// records the result in a resumable CSV dataset. It is designed for cron.
package main

import (
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"syscall"
	"text/template"
	"time"

	"mgwiki-editor/native/internal/backlog"
)

const (
	wikiName         = "popular-articles.wiki"
	absentName       = "absent.txt"
	absentTitlesPath = "data/absent-english-titles.json"
	datasetPath      = "data/backlog/popular-articles.csv"
	promptPath       = "docs/prompts/backlog-article-prompt.txt"
	skipAboveChars   = 30_000
	existingTimeout  = 2 * time.Minute
)

var errLocked = errors.New("another backlog run is active")
var wikidataItemID = regexp.MustCompile(`^Q[1-9][0-9]*$`)

type paths struct {
	project      string
	wiki         string
	absent       string
	absentTitles string
	dataset      string
	prompt       string
	runs         string
}

type receipt struct {
	Status      string `json:"status"`
	Destination string `json:"destination"`
	RevisionID  int64  `json:"revision_id"`
	URL         string `json:"url"`
}

type agentResult struct {
	Status       string `json:"status"`
	SandboxTitle string `json:"sandbox_title"`
	RevisionID   int64  `json:"revision_id"`
	Receipt      string `json:"receipt"`
	Notes        string `json:"notes"`
}

type jobState struct {
	CreatedAt   string `json:"created_at"`
	Destination string `json:"destination"`
	Source      struct {
		Language       string `json:"language"`
		RequestedTitle string `json:"requested_title"`
		Title          string `json:"title"`
	} `json:"source"`
}

type runResult struct {
	Model     string        `json:"model"`
	JobID     string        `json:"job_id"`
	LogPath   string        `json:"log_path"`
	Started   time.Time     `json:"started_at"`
	Duration  time.Duration `json:"-"`
	ExitCode  int           `json:"exit_code"`
	TimedOut  bool          `json:"timed_out"`
	SessionID string        `json:"session_id,omitempty"`
	Error     string        `json:"error,omitempty"`
	err       error
}

type attemptOutcome struct {
	Run        runResult
	JobDir     string
	Status     string
	Receipt    string
	RevisionID int64
	Message    string
}

type existingStatus struct {
	QID            string `json:"qid"`
	Finished       string `json:"finished"`
	Evidence       int64  `json:"evidence"`
	SourceLanguage string `json:"source_language"`
	SourceTitle    string `json:"source_title"`
	SourceQID      string `json:"source_qid"`
	TargetTitle    string `json:"target_title"`
	TargetQID      string `json:"target_qid"`
	RevisionID     int64  `json:"revision_id"`
	Exists         bool   `json:"exists"`
	Chars          int    `json:"chars"`
	URL            string `json:"url"`
}

type existingChecker func(paths, backlog.Entry) (existingStatus, error)

type promptData struct {
	Article     string
	QID         string
	Lang        string
	LangName    string
	SourceTitle string
	SourceURL   string
	SourceChars int
	JobDir      string
	Date        string
}

func main() {
	if err := execute(); err != nil {
		fmt.Fprintf(os.Stderr, "mgwiki-backlog: %v\n", err)
		os.Exit(1)
	}
}

func execute() error {
	args := os.Args[1:]
	command := "run"
	if len(args) > 0 && !strings.HasPrefix(args[0], "-") {
		command = args[0]
		args = args[1:]
	}

	flags := flag.NewFlagSet("mgwiki-backlog "+command, flag.ContinueOnError)
	flags.SetOutput(os.Stderr)
	model := flags.String("model", "openai/gpt-6-sol#medium",
		"primary OpenCode model as provider/model#variant")
	fallbackModel := flags.String("fallback-model", "deepseek/deepseek-flash",
		"fallback OpenCode model, used when the primary model is unavailable before work starts")
	timeout := flags.Duration("timeout", 4*time.Hour,
		"maximum duration of one OpenCode agent run")
	if err := flags.Parse(args); err != nil {
		if errors.Is(err, flag.ErrHelp) {
			return nil
		}
		return err
	}
	if flags.NArg() != 0 {
		return fmt.Errorf("unexpected arguments: %s", strings.Join(flags.Args(), " "))
	}

	project, err := os.Getwd()
	if err != nil {
		return err
	}
	p := newPaths(project)
	switch command {
	case "unblock", "resume-unblocked", "blocked-status":
		return recoverBlocked(p, command, *fallbackModel, *timeout)
	case "run":
		return runOne(p, *model, *fallbackModel, *timeout)
	case "init":
		return initDataset(p)
	case "status":
		return printStatus(p)
	case "refresh-sources":
		unlock, err := lockFile(filepath.Join(filepath.Dir(p.dataset), ".lock"))
		if err != nil {
			return err
		}
		defer unlock()
		return inspectDataset(p, true)
	default:
		return fmt.Errorf("unknown command %q (use run, init, status, refresh-sources, unblock, resume-unblocked or blocked-status)", command)
	}
}

func newPaths(project string) paths {
	return paths{
		project:      project,
		wiki:         filepath.Join(project, wikiName),
		absent:       filepath.Join(project, absentName),
		absentTitles: filepath.Join(project, filepath.FromSlash(absentTitlesPath)),
		dataset:      filepath.Join(project, filepath.FromSlash(datasetPath)),
		prompt:       filepath.Join(project, filepath.FromSlash(promptPath)),
		runs:         filepath.Join(project, "runs"),
	}
}

func initDataset(p paths) error {
	if err := os.MkdirAll(filepath.Dir(p.dataset), 0o755); err != nil {
		return err
	}
	unlock, err := lockFile(filepath.Join(filepath.Dir(p.dataset), ".lock"))
	if err != nil {
		if errors.Is(err, errLocked) {
			return errors.New("another backlog run is active; dataset was not changed")
		}
		return err
	}
	defer unlock()
	entries, err := backlog.InitDataset(p.wiki, p.dataset)
	if err != nil {
		return err
	}
	changed, err := applyPriorities(p, entries)
	if err != nil {
		return err
	}
	if changed {
		if err := backlog.SaveCSV(p.dataset, entries); err != nil {
			return err
		}
	}
	printSummary(p, entries)
	return nil
}

func printStatus(p paths) error {
	return inspectDataset(p, false)
}

func inspectDataset(p paths, persist bool) error {
	if _, err := os.Stat(p.dataset); err != nil {
		if errors.Is(err, os.ErrNotExist) {
			return fmt.Errorf("dataset missing; run: %s init", filepath.Base(os.Args[0]))
		}
		return err
	}
	entries, err := backlog.LoadCSV(p.dataset)
	if err != nil {
		return err
	}
	changed, err := applyPriorities(p, entries)
	if err != nil {
		return err
	}
	if persist && changed {
		if err := backlog.SaveCSV(p.dataset, entries); err != nil {
			return err
		}
	}
	printSummary(p, entries)
	return nil
}

func printSummary(p paths, entries []backlog.Entry) {
	counts := backlog.Counts(entries)
	status := func(name string) int { return counts[name] }
	fmt.Printf("deferred=%d\n", status(backlog.StatusDeferred))
	fmt.Printf("dataset: %s\n", p.dataset)
	fmt.Printf("articles: %d (usable: %d, unsupported: %d, retired: %d)\n",
		len(entries), backlog.Usable(entries), status(backlog.StatusUnsupported), status(backlog.StatusRetired))
	fmt.Printf("status: pending=%d running=%d done=%d failed=%d timeout=%d needs-review=%d skipped=%d\n",
		status(backlog.StatusPending), status(backlog.StatusRunning), status(backlog.StatusDone),
		status(backlog.StatusFailed), status(backlog.StatusTimeout), status(backlog.StatusNeedsReview),
		status(backlog.StatusSkipped))
	absentCount, popularCount := 0, 0
	for _, entry := range entries {
		switch entry.Origin {
		case "absent":
			absentCount++
		case "popular":
			popularCount++
		}
	}
	fmt.Printf("priority: absent=%d popular=%d\n", absentCount, popularCount)
	if next := backlog.Next(entries); next != nil {
		fmt.Printf("next: %s %s [%s/%s] %s (%d chars)\n",
			next.QID, next.Article, next.Origin, next.PreferredLang, next.SourceTitle, next.SourceChars)
	} else {
		fmt.Println("next: none")
	}
}

func selectEntry(p paths, entries []backlog.Entry, check existingChecker) (*backlog.Entry, error) {
	for {
		next := backlog.Next(entries)
		if next == nil {
			return nil, nil
		}
		status, err := check(p, *next)
		if err != nil {
			var probe *probeError
			if errors.As(err, &probe) {
				next.LastError = truncate(err.Error(), 500)
				next.Status = backlog.StatusNeedsReview
				if probe.temporary {
					if err := deferProbe(p, next); err != nil {
						return nil, err
					}
				}
				fmt.Printf("preflight %s %s: %s\n", next.QID, next.Status, next.LastError)
				return nil, backlog.SaveCSV(p.dataset, entries)
			}
			// A failed read-only probe must not block the queue; the editor still
			// checks the existing article before writing.
			fmt.Printf("warning: existing-article check failed for %s %s: %v; continuing\n",
				next.QID, next.Article, err)
			return next, nil
		}
		if status.SourceTitle != "" && status.SourceTitle != next.SourceTitle {
			if status.QID != next.QID || status.SourceLanguage != next.PreferredLang {
				return nil, errors.New("unverified source redirect")
			}
			fmt.Printf("source resolved %s %q -> %q\n", next.QID, next.SourceTitle, status.SourceTitle)
			backlog.ResolveSource(next, status.SourceTitle)
		}
		if reason := status.disposition(); reason != "" {
			next.Status = backlog.StatusDone
			next.FinishedAt = time.Now().Format(time.RFC3339)
			next.LastError = reason
			if err := backlog.SaveCSV(p.dataset, entries); err != nil {
				return nil, err
			}
			fmt.Printf("finished %s: %s\n", next.QID, reason)
			continue
		}
		if !status.Exists || status.Chars <= skipAboveChars ||
			!wikidataItemID.MatchString(status.SourceQID) || status.SourceQID != status.TargetQID {
			return next, nil
		}
		next.Status = backlog.StatusSkipped
		next.FinishedAt = time.Now().Format(time.RFC3339)
		next.LastError = fmt.Sprintf("existing mg article %q (%s) has %d chars (> %d); skipped",
			status.TargetTitle, status.TargetQID, status.Chars, skipAboveChars)
		if err := backlog.SaveCSV(p.dataset, entries); err != nil {
			return nil, err
		}
		fmt.Printf("skip %s %s existing=%q chars=%d\n",
			next.QID, next.Article, status.TargetTitle, status.Chars)
	}
}

func checkExistingArticle(p paths, entry backlog.Entry) (existingStatus, error) {
	directory, err := os.MkdirTemp("", "mgwiki-backlog-existing-")
	if err != nil {
		return existingStatus{}, err
	}
	defer os.RemoveAll(directory)
	output := filepath.Join(directory, "status.json")
	ctx, cancel := context.WithTimeout(context.Background(), existingTimeout)
	defer cancel()
	command := exec.CommandContext(ctx, "python3", "-m", "mgwiki_editor", "existing-article",
		"--lang", entry.PreferredLang,
		"--title", entry.SourceTitle,
		"--backlog-qid", entry.QID,
		"--output", output,
	)
	command.Dir = p.project
	command.Env = os.Environ()
	var stdout, stderr bytes.Buffer
	command.Stdout = &stdout
	command.Stderr = &stderr
	if err := command.Run(); err != nil {
		detail := strings.TrimSpace(stderr.String())
		if detail == "" {
			detail = strings.TrimSpace(stdout.String())
		}
		lines := strings.Split(detail, "\n")
		last := lines[len(lines)-1]
		return existingStatus{}, &probeError{fmt.Errorf("existing-article check: %v: %s", err, truncate(last, 400)), ctx.Err() != nil || temporaryProbe.MatchString(last)}
	}
	var status existingStatus
	if err := readJSON(output, &status); err != nil {
		return existingStatus{}, &probeError{fmt.Errorf("existing-article check output: %w", err), false}
	}
	return status, nil
}

func runOne(p paths, model, fallbackModel string, timeout time.Duration) error {
	return runOneWithChecker(p, model, fallbackModel, timeout, checkExistingArticle)
}

func runOneWithChecker(p paths, model, fallbackModel string, timeout time.Duration, check existingChecker) error {
	if timeout <= 0 {
		return errors.New("timeout must be positive")
	}
	if _, err := os.Stat(p.wiki); err != nil {
		return fmt.Errorf("backlog source %s: %w", p.wiki, err)
	}
	if _, err := os.Stat(p.prompt); err != nil {
		return fmt.Errorf("prompt template %s: %w", p.prompt, err)
	}
	opencodeBinary := os.Getenv("OPENCODE_BIN")
	if opencodeBinary == "" {
		opencodeBinary = "opencode"
	}
	if _, err := exec.LookPath(opencodeBinary); err != nil {
		return fmt.Errorf("OpenCode executable %q: %w", opencodeBinary, err)
	}

	if err := os.MkdirAll(filepath.Dir(p.dataset), 0o755); err != nil {
		return err
	}
	unlock, err := lockFile(filepath.Join(filepath.Dir(p.dataset), ".lock"))
	if err != nil {
		if errors.Is(err, errLocked) {
			fmt.Println("another backlog run is active; exiting without changes")
			return nil
		}
		return err
	}
	defer unlock()

	entries, err := loadOrInit(p)
	if err != nil {
		return err
	}
	prioritiesChanged, err := applyPriorities(p, entries)
	if err != nil {
		return err
	}
	staleChanged := recoverStale(p, entries, timeout)
	if prioritiesChanged || staleChanged {
		if err := backlog.SaveCSV(p.dataset, entries); err != nil {
			return err
		}
	}
	if handled, err := resumeDue(p, entries, timeout); handled || err != nil {
		return err
	}
	deadline := time.Now().Add(timeout)
	entry, err := selectEntry(p, entries, check)
	if err != nil {
		return err
	}
	if entry == nil {
		fmt.Println("no article dispatched this run")
		printSummary(p, entries)
		return nil
	}
	index := -1
	for i := range entries {
		if &entries[i] == entry {
			index = i
			break
		}
	}
	if index < 0 {
		return errors.New("internal error: next article is not in the dataset")
	}
	entry = &entries[index]
	if time.Until(deadline) <= 0 {
		return fmt.Errorf("preflight exhausted the run budget; queue retained")
	}
	started := time.Now()
	entry.Status = backlog.StatusRunning
	entry.Attempts++
	entry.StartedAt = started.Format(time.RFC3339)
	entry.FinishedAt = ""
	entry.LastError = ""
	entry.LastModel = model
	jobID := backlog.JobID(*entry, started, entry.Attempts)
	entry.Job = filepath.ToSlash(filepath.Join("runs", jobID))
	if err := backlog.SaveCSV(p.dataset, entries); err != nil {
		return err
	}

	fmt.Printf("starting %s %s [%s] job=%s model=%s\n",
		entry.QID, entry.Article, entry.PreferredLang, jobID, model)
	outcome := performAttempt(p, entry, jobID, model, started, time.Until(deadline))

	if outcome.Status == backlog.StatusFailed && fallbackModel != "" && time.Until(deadline) > 0 &&
		fallbackEligible(outcome, timeout) {
		reason := providerFailureReason(outcome.Run.LogPath)
		fmt.Printf("primary model=%s failed before work started: reason=%q exit_code=%d duration=%s log=%s; trying fallback model=%s\n",
			model, reason, outcome.Run.ExitCode, outcome.Run.Duration.Round(time.Second),
			relativePath(p.project, outcome.Run.LogPath), fallbackModel)
		entry.Attempts++
		entry.LastModel = fallbackModel
		fallbackStarted := time.Now()
		fallbackID := backlog.JobID(*entry, fallbackStarted, entry.Attempts)
		entry.Job = filepath.ToSlash(filepath.Join("runs", fallbackID))
		entry.LastError = "primary model attempt: " + truncate(outcomeMessage(outcome), 400)
		if err := backlog.SaveCSV(p.dataset, entries); err != nil {
			return err
		}
		outcome = performAttempt(p, entry, fallbackID, fallbackModel, fallbackStarted, time.Until(deadline))
	}

	return finishEntry(p, entries, entry, outcome)
}

func finishEntry(p paths, entries []backlog.Entry, entry *backlog.Entry, outcome attemptOutcome) error {
	entry.Status = outcome.Status
	entry.FinishedAt = time.Now().Format(time.RFC3339)
	entry.LastError = ""
	if outcome.Status != backlog.StatusDone || outcome.Message != "" {
		entry.LastError = truncate(outcomeMessage(outcome), 1500)
	}
	if outcome.JobDir != "" {
		entry.Job = relativePath(p.project, outcome.JobDir)
	}
	entry.Receipt = ""
	if outcome.Receipt != "" {
		entry.Receipt = relativePath(p.project, outcome.Receipt)
	}
	if err := backlog.SaveCSV(p.dataset, entries); err != nil {
		return err
	}
	fmt.Printf("finished %s %s status=%s job=%s\n",
		entry.QID, entry.Article, entry.Status, entry.Job)
	if outcome.Status == backlog.StatusDone && outcome.Receipt != "" {
		fmt.Printf("receipt: %s revision=%d\n", entry.Receipt, outcome.RevisionID)
	}
	if outcome.Status != backlog.StatusDone {
		fmt.Printf("error: %s\n", entry.LastError)
	}
	return nil
}

func performAttempt(p paths, entry *backlog.Entry, jobID, model string, started time.Time, timeout time.Duration) attemptOutcome {
	promptData := promptData{
		Article:     entry.Article,
		QID:         entry.QID,
		Lang:        entry.PreferredLang,
		LangName:    backlog.LanguageNames[entry.PreferredLang],
		SourceTitle: entry.SourceTitle,
		SourceURL:   entry.SourceURL,
		SourceChars: entry.SourceChars,
		JobDir:      filepath.ToSlash(filepath.Join("runs", jobID)),
		Date:        started.Format("2006-01-02"),
	}
	prompt, err := renderPrompt(p.prompt, promptData)
	if err != nil {
		return attemptOutcome{
			Status:  backlog.StatusFailed,
			Run:     runResult{Model: model, JobID: jobID, Started: started, Error: err.Error(), err: err},
			Message: err.Error(),
		}
	}
	if model == lunaLow || model == lunaMedium {
		prompt += checkpointInstructions
	}
	controlDir := filepath.Join(p.runs, "backlog-control", jobID)
	if err := os.MkdirAll(controlDir, 0o755); err != nil {
		return attemptOutcome{
			Status:  backlog.StatusFailed,
			Run:     runResult{Model: model, JobID: jobID, Started: started, Error: err.Error(), err: err},
			Message: err.Error(),
		}
	}
	promptFile := filepath.Join(controlDir, "prompt.txt")
	if err := os.WriteFile(promptFile, []byte(prompt), 0o644); err != nil {
		return attemptOutcome{Status: backlog.StatusFailed, Run: runResult{Model: model, JobID: jobID, Started: started, Error: err.Error(), err: err}, Message: err.Error()}
	}
	if err := writeJSON(filepath.Join(controlDir, "request.json"), map[string]any{
		"created_at":  started.Format(time.RFC3339),
		"model":       model,
		"timeout_sec": int(timeout.Seconds()),
		"entry":       entry,
		"job_dir":     promptData.JobDir,
		"prompt_path": filepath.ToSlash(filepath.Join("runs", "backlog-control", jobID, "prompt.txt")),
	}); err != nil {
		return attemptOutcome{Status: backlog.StatusFailed, Run: runResult{Model: model, JobID: jobID, Started: started, Error: err.Error(), err: err}, Message: err.Error()}
	}
	logPath := filepath.Join(controlDir, "opencode.log")
	_, prior := os.Lstat(filepath.Join(p.runs, jobID))
	run := executeAgent(p, jobID, model, prompt, logPath, timeout, "")
	var stages []string
	if (model == lunaLow || model == lunaMedium) && os.IsNotExist(prior) {
		run, stages = continueArticle(p, entry, run, timeout)
	}
	return recordAttempt(p, entry, run, started, logPath, stages, 0)
}

func recordAttempt(p paths, entry *backlog.Entry, run runResult, started time.Time, logPath string, stages []string, retries int) attemptOutcome {
	jobID, model, controlDir := run.JobID, run.Model, filepath.Dir(logPath)
	jobDir := findJobDir(p, entry, jobID, started)
	status, receiptPath, revisionID, message := evaluate(jobDir, run)
	if jobDir == "" && !run.TimedOut && run.Error == "" {
		memo := filepath.Join(p.runs, jobID, "deferred-issues.md")
		if fileExists(memo) {
			message = "initialization incomplete (no job.json); see " + relativePath(p.project, memo)
		}
	}
	status, message = recoveryDisposition(p, entry, run, jobDir, status, message, retries)
	record := map[string]any{
		"job_id":                  jobID,
		"model":                   model,
		"started_at":              run.Started.Format(time.RFC3339),
		"duration_sec":            int(run.Duration.Seconds()),
		"exit_code":               run.ExitCode,
		"timed_out":               run.TimedOut,
		"session_id":              run.SessionID,
		"log":                     relativePath(p.project, logPath),
		"continued_stages":        stages,
		"last_log":                relativePath(p.project, run.LogPath),
		"job_dir":                 relativePath(p.project, jobDir),
		"status":                  status,
		"receipt":                 relativePath(p.project, receiptPath),
		"revision_id":             revisionID,
		"error":                   message,
		"provider_failure_reason": providerFailureReason(logPath),
	}
	_ = writeJSON(filepath.Join(controlDir, "attempt-"+strconv.Itoa(entry.Attempts)+".json"), record)
	return attemptOutcome{
		Run:        run,
		JobDir:     jobDir,
		Status:     status,
		Receipt:    receiptPath,
		RevisionID: revisionID,
		Message:    message,
	}
}

func executeAgent(p paths, jobID, model, prompt, logPath string, timeout time.Duration, session string) runResult {
	return launchAgent(p, jobID, model, prompt, logPath, timeout, session, "mgwiki-editor")
}

func launchAgent(p paths, jobID, model, prompt, logPath string, timeout time.Duration, session, agent string) runResult {
	binary := os.Getenv("OPENCODE_BIN")
	if binary == "" {
		binary = "opencode"
	}
	args := []string{
		"--standalone", "run",
		"--agent", agent,
		"--model", model,
		"--format", "json",
	}
	if agent == "mgwiki-editor" {
		args = append(args, "--auto")
	}
	if session == "" {
		args = append(args, "--archived", "--title", "backlog "+jobID)
	} else {
		args = append(args, "--session", session)
	}
	args = append(args, prompt)
	command := exec.Command(binary, args...)
	command.Dir = p.project
	command.Env = append(os.Environ(), "MGWIKI_BACKLOG_JOB=runs/"+jobID, "MGWIKI_BACKLOG_SIGNAL="+filepath.Base(logPath)+".json")
	command.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
	logFile, err := os.Create(logPath)
	if err != nil {
		return runResult{Model: model, JobID: jobID, LogPath: logPath, Started: time.Now(), Error: err.Error(), err: err}
	}
	command.Stdout = logFile
	command.Stderr = logFile
	started := time.Now()
	result := runResult{Model: model, JobID: jobID, LogPath: logPath, Started: started}
	if err := command.Start(); err != nil {
		logFile.Close()
		result.Error = err.Error()
		result.err = err
		result.Duration = time.Since(started)
		return result
	}
	done := make(chan error, 1)
	go func() { done <- command.Wait() }()
	timer := time.NewTimer(timeout)
	defer timer.Stop()
	var waitErr error
	select {
	case waitErr = <-done:
	case <-timer.C:
		result.TimedOut = true
		_ = syscall.Kill(-command.Process.Pid, syscall.SIGTERM)
		select {
		case waitErr = <-done:
		case <-time.After(30 * time.Second):
			_ = syscall.Kill(-command.Process.Pid, syscall.SIGKILL)
			waitErr = <-done
		}
	}
	logFile.Close()
	result.Duration = time.Since(started)
	result.ExitCode = exitCode(waitErr)
	result.SessionID = findSessionID(logPath)
	if waitErr != nil {
		result.Error = waitErr.Error()
		result.err = waitErr
	}
	return result
}

func findJobDir(p paths, entry *backlog.Entry, jobID string, started time.Time) string {
	expected := filepath.Join(p.project, "runs", jobID)
	if fileExists(filepath.Join(expected, "job.json")) {
		return expected
	}
	items, err := os.ReadDir(p.runs)
	if err != nil {
		return ""
	}
	best, bestTime := "", time.Time{}
	for _, item := range items {
		if !item.IsDir() {
			continue
		}
		directory := filepath.Join(p.runs, item.Name())
		info, err := item.Info()
		if err != nil || info.ModTime().Before(started.Add(-10*time.Minute)) {
			continue
		}
		var state jobState
		if readJSON(filepath.Join(directory, "job.json"), &state) != nil {
			continue
		}
		if !strings.EqualFold(state.Source.Language, entry.PreferredLang) {
			continue
		}
		title := state.Source.RequestedTitle
		if title == "" {
			title = state.Source.Title
		}
		if !sameTitle(title, entry.SourceTitle) {
			continue
		}
		if state.CreatedAt != "" {
			created, err := time.Parse(time.RFC3339Nano, state.CreatedAt)
			if err == nil && created.Before(started.Add(-10*time.Minute)) {
				continue
			}
		}
		if best == "" || info.ModTime().After(bestTime) {
			best, bestTime = directory, info.ModTime()
		}
	}
	return best
}

func evaluate(jobDir string, run runResult) (string, string, int64, string) {
	if jobDir == "" {
		if run.TimedOut {
			return backlog.StatusTimeout, "", 0, "timed out before a job directory was created"
		}
		if run.Error != "" {
			return backlog.StatusFailed, "", 0, errorWithLog(run)
		}
		return backlog.StatusFailed, "", 0, "agent exited without creating a job directory"
	}
	receiptPath := filepath.Join(jobDir, "receipt.json")
	if value, ok := readReceipt(receiptPath); ok {
		if confirmed(value) {
			return backlog.StatusDone, receiptPath, value.RevisionID, ""
		}
		return backlog.StatusNeedsReview, receiptPath, value.RevisionID,
			"receipt status is not confirmed: " + value.Status
	}
	if value, ok := readAgentResult(filepath.Join(jobDir, "backlog-result.json")); ok {
		switch strings.ToLower(value.Status) {
		case "blocked", "needs-review", "needs_review":
			return backlog.StatusNeedsReview, "", value.RevisionID,
				"agent reported " + value.Status + ": " + value.Notes
		case "done":
			return backlog.StatusNeedsReview, "", value.RevisionID,
				"agent reported done without a confirmed receipt"
		}
	}
	if run.TimedOut {
		return backlog.StatusTimeout, "", 0, "timed out after " + run.Duration.Round(time.Second).String()
	}
	if run.Error != "" {
		return backlog.StatusFailed, "", 0, errorWithLog(run)
	}
	return backlog.StatusFailed, "", 0, "agent exited without a confirmed receipt"
}

func errorWithLog(run runResult) string {
	message := run.Error
	if excerpt := logExcerpt(run.LogPath); excerpt != "" {
		message += ": " + excerpt
	}
	return message
}

func logExcerpt(path string) string {
	text := readTail(path, 8*1024)
	lines := strings.Split(text, "\n")
	for i := len(lines) - 1; i >= 0; i-- {
		line := strings.TrimSpace(lines[i])
		if line != "" {
			return truncate(line, 400)
		}
	}
	return ""
}

func confirmed(value receipt) bool {
	return strings.EqualFold(strings.TrimSpace(value.Status), "confirmed") && value.RevisionID > 0
}

func fallbackEligible(outcome attemptOutcome, timeout time.Duration) bool {
	run := outcome.Run
	if run.TimedOut {
		return false
	}
	if outcome.JobDir != "" {
		return false
	}
	if time.Since(run.Started) > 30*time.Minute || run.Duration > timeout {
		return false
	}
	return providerFailureReason(run.LogPath) != ""
}

// Only transport error events (or plain CLI diagnostics) establish provider
// failure. Tool output and model prose can quote policy, source text or errors
// unrelated to the provider. Any tool execution means work already started.
func providerFailureReason(path string) string {
	file, err := os.Open(path)
	if err != nil {
		return ""
	}
	defer file.Close()
	scanner := bufio.NewScanner(file)
	scanner.Buffer(make([]byte, 64*1024), 1024*1024)
	reason := ""
	for scanner.Scan() {
		line := scanner.Text()
		var event struct {
			Type  string          `json:"type"`
			Error json.RawMessage `json:"error"`
		}
		if json.Unmarshal([]byte(line), &event) == nil {
			if event.Type == "tool_use" {
				return ""
			}
			if event.Type != "error" || len(event.Error) == 0 {
				continue
			}
			line = string(event.Error)
		}
		if match := providerFailure.FindStringIndex(line); match != nil {
			// Center on evidence rather than truncating a long JSON prefix.
			start := match[0] - 100
			if start < 0 {
				start = 0
			}
			reason = truncate(strings.TrimSpace(line[start:]), 1000)
		}
	}
	if scanner.Err() != nil {
		// Incomplete evidence must not authorize another attempt.
		return ""
	}
	return reason
}

var providerFailure = regexp.MustCompile(`(?i)(model[^\n]{0,80}(not found|unavailable|unknown|invalid|does not exist|disabled)|(unknown|invalid|unsupported)[^\n]{0,40}model|provider[^\n]{0,80}(not found|unavailable|error|disabled)|rate.?limit|usage.?limit|quota|insufficient|overloaded|over capacity|capacity exceeded|authentication|unauthorized|forbidden|api.?key|no available|connection refused|temporarily unavailable|429)`)

func renderPrompt(path string, data promptData) (string, error) {
	body, err := os.ReadFile(path)
	if err != nil {
		return "", err
	}
	value, err := template.New("prompt").Option("missingkey=error").Parse(string(body))
	if err != nil {
		return "", err
	}
	var buffer bytes.Buffer
	if err := value.Execute(&buffer, data); err != nil {
		return "", err
	}
	return buffer.String(), nil
}

func loadOrInit(p paths) ([]backlog.Entry, error) {
	entries, err := backlog.LoadCSV(p.dataset)
	if err == nil {
		return entries, nil
	}
	if !errors.Is(err, os.ErrNotExist) {
		return nil, err
	}
	return backlog.InitDataset(p.wiki, p.dataset)
}

// defaultAbsentEnglishTitles handles absent labels that are redirects or
// missing QID labels. data/absent-english-titles.json can add or override them.
var defaultAbsentEnglishTitles = map[string]string{
	"Q25326":    "Mollusca",
	"Q5185":     "Nematode",
	"Q13217298": "Giza pyramid complex",
}

func loadAbsent(p paths) ([]backlog.AbsentEntry, map[string]string, error) {
	file, err := os.Open(p.absent)
	if err != nil {
		if errors.Is(err, os.ErrNotExist) {
			return nil, defaultAbsentEnglishTitles, nil
		}
		return nil, nil, err
	}
	defer file.Close()
	items, err := backlog.ParseAbsent(file)
	if err != nil {
		return nil, nil, err
	}
	titles := make(map[string]string, len(defaultAbsentEnglishTitles))
	for key, value := range defaultAbsentEnglishTitles {
		titles[key] = value
	}
	var overrides map[string]string
	if err := readJSON(p.absentTitles, &overrides); err == nil {
		for key, value := range overrides {
			if value != "" {
				titles[key] = value
			}
		}
	} else if !errors.Is(err, os.ErrNotExist) {
		return nil, nil, err
	}
	return items, titles, nil
}

func applyPriorities(p paths, entries []backlog.Entry) (bool, error) {
	absent, titles, err := loadAbsent(p)
	if err != nil {
		return false, err
	}
	if absent == nil {
		return false, nil
	}
	return backlog.ApplyPriorities(entries, absent, titles), nil
}

func recoverStale(p paths, entries []backlog.Entry, timeout time.Duration) bool {
	now := time.Now()
	changed := false
	for i := range entries {
		if entries[i].Status != backlog.StatusRunning {
			continue
		}
		started, err := time.Parse(time.RFC3339, entries[i].StartedAt)
		if err == nil && now.Sub(started) < timeout+30*time.Minute {
			continue
		}
		if entries[i].Receipt != "" {
			if value, ok := readReceipt(filepath.Join(p.project, filepath.FromSlash(entries[i].Receipt))); ok && confirmed(value) {
				entries[i].Status = backlog.StatusDone
				entries[i].FinishedAt = now.Format(time.RFC3339)
				entries[i].LastError = ""
				changed = true
				continue
			}
		}
		entries[i].Status = backlog.StatusNeedsReview
		entries[i].FinishedAt = now.Format(time.RFC3339)
		entries[i].LastError = "stale running state; inspect the job and receipt before retrying"
		changed = true
	}
	return changed
}

func lockFile(path string) (func(), error) {
	file, err := os.OpenFile(path, os.O_CREATE|os.O_RDWR, 0o644)
	if err != nil {
		return nil, err
	}
	if err := syscall.Flock(int(file.Fd()), syscall.LOCK_EX|syscall.LOCK_NB); err != nil {
		file.Close()
		if errors.Is(err, syscall.EWOULDBLOCK) {
			return nil, errLocked
		}
		return nil, err
	}
	return func() {
		_ = syscall.Flock(int(file.Fd()), syscall.LOCK_UN)
		_ = file.Close()
	}, nil
}

func readReceipt(path string) (receipt, bool) {
	var value receipt
	if readJSON(path, &value) != nil {
		return value, false
	}
	return value, true
}

func readAgentResult(path string) (agentResult, bool) {
	var value agentResult
	if readJSON(path, &value) != nil {
		return value, false
	}
	return value, true
}

func readJSON(path string, target any) error {
	body, err := os.ReadFile(path)
	if err != nil {
		return err
	}
	return json.Unmarshal(body, target)
}

func writeJSON(path string, value any) error {
	body, err := json.MarshalIndent(value, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(path, append(body, '\n'), 0o644)
}

func fileExists(path string) bool {
	info, err := os.Stat(path)
	return err == nil && !info.IsDir()
}

func sameTitle(left, right string) bool {
	normalize := func(value string) string {
		value = strings.ReplaceAll(value, "_", " ")
		return strings.ToLower(strings.Join(strings.Fields(value), " "))
	}
	return normalize(left) == normalize(right)
}

func relativePath(project, path string) string {
	if path == "" {
		return ""
	}
	value, err := filepath.Rel(project, path)
	if err != nil {
		return filepath.ToSlash(path)
	}
	return filepath.ToSlash(value)
}

func exitCode(err error) int {
	if err == nil {
		return 0
	}
	var exit *exec.ExitError
	if errors.As(err, &exit) {
		return exit.ExitCode()
	}
	return -1
}

func findSessionID(path string) string {
	body := readHead(path, 2*1024*1024)
	match := regexp.MustCompile(`\bses_[A-Za-z0-9]+\b`).FindString(body)
	return match
}

func readHead(path string, limit int64) string {
	file, err := os.Open(path)
	if err != nil {
		return ""
	}
	defer file.Close()
	body, err := io.ReadAll(io.LimitReader(file, limit))
	if err != nil {
		return ""
	}
	return string(body)
}

func readTail(path string, limit int64) string {
	file, err := os.Open(path)
	if err != nil {
		return ""
	}
	defer file.Close()
	info, err := file.Stat()
	if err != nil {
		return ""
	}
	offset := info.Size() - limit
	if offset < 0 {
		offset = 0
	}
	if _, err := file.Seek(offset, io.SeekStart); err != nil {
		return ""
	}
	body, err := io.ReadAll(io.LimitReader(file, limit))
	if err != nil {
		return ""
	}
	return string(body)
}

func outcomeMessage(outcome attemptOutcome) string {
	if outcome.Message != "" {
		return outcome.Message
	}
	if outcome.Run.Error != "" {
		return outcome.Run.Error
	}
	if outcome.Run.TimedOut {
		return "timed out"
	}
	return "no confirmed receipt"
}

func truncate(value string, limit int) string {
	value = strings.Join(strings.Fields(value), " ")
	if len(value) <= limit {
		return value
	}
	return value[:limit] + "..."
}
