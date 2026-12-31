// Package backlog parses the popular-articles wikitable into a resumable
// execution dataset and selects the next article to translate.
package backlog

import (
	"bufio"
	"encoding/csv"
	"errors"
	"fmt"
	"io"
	"net/url"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
	"time"
)

// Entry is one row of the popular-articles backlog together with its execution
// state. QID is the stable key; rank is only the current popularity position.
type Entry struct {
	Rank          int
	QID           string
	Article       string
	Priority      int
	QueueRank     int
	Origin        string
	PreferredLang string
	SourceTitle   string
	SourceChars   int
	SourceURL     string
	Largest       string
	Status        string
	Attempts      int
	Job           string
	Receipt       string
	StartedAt     string
	FinishedAt    string
	LastModel     string
	LastError     string
}

// AbsentEntry is one QID from absent.txt. Rank is the file order.
type AbsentEntry struct {
	Rank  int
	QID   string
	Label string
}

const (
	StatusPending     = "pending"
	StatusUnsupported = "unsupported"
	StatusRunning     = "running"
	StatusDone        = "done"
	StatusFailed      = "failed"
	StatusTimeout     = "timeout"
	StatusDeferred    = "deferred"
	StatusNeedsReview = "needs-review"
	StatusRetired     = "retired"
	StatusSkipped     = "skipped"
)

// PreferredLanguages is the requested source preference order. It is used to
// break ties between equally large source articles; character count wins.
var PreferredLanguages = []string{"en", "fr", "es"}

// LanguageNames maps wiki language codes to names used in the agent prompt.
var LanguageNames = map[string]string{
	"en": "English",
	"fr": "French",
	"es": "Spanish",
}

var (
	rowLink     = regexp.MustCompile(`\[\[d:(Q[0-9]+)\|([^\]|]+)\]\]`)
	genericLink = regexp.MustCompile(`\[\[([^\]|]+)\|([^\]]+)\]\]`)
	largestLink = regexp.MustCompile(`\[\[([^:\]]+):([^|\]]+)\|([^:\]]+):([0-9][0-9,]*)\]\]`)
)

var csvHeader = []string{
	"rank",
	"qid",
	"article",
	"priority",
	"queue_rank",
	"origin",
	"preferred_lang",
	"source_title",
	"source_chars",
	"source_url",
	"largest",
	"status",
	"attempts",
	"job",
	"receipt",
	"started_at",
	"finished_at",
	"last_model",
	"last_error",
}

// requiredHeader is the original schema. Newer priority columns are optional so
// a dataset written by an older running binary still loads and upgrades cleanly.
var requiredHeader = []string{
	"rank",
	"qid",
	"article",
	"preferred_lang",
	"source_title",
	"source_chars",
	"source_url",
	"largest",
	"status",
	"attempts",
	"job",
	"receipt",
	"started_at",
	"finished_at",
	"last_model",
	"last_error",
}

var absentLink = regexp.MustCompile(`\[\[d:(Q[0-9]+)\|([^\]|]+)\]\]`)

// ParseWiki reads the MediaWiki table in popular-articles.wiki.
func ParseWiki(r io.Reader) ([]Entry, error) {
	scanner := bufio.NewScanner(r)
	scanner.Buffer(make([]byte, 64*1024), 4*1024*1024)
	var entries []Entry
	lineNumber := 0
	for scanner.Scan() {
		lineNumber++
		line := strings.TrimSuffix(scanner.Text(), "\r")
		if !strings.HasPrefix(line, "|") ||
			strings.HasPrefix(line, "|-") ||
			strings.HasPrefix(line, "|}") {
			continue
		}
		cells := strings.Split(line, "||")
		if len(cells) < 8 {
			continue
		}
		rank, err := strconv.Atoi(strings.TrimSpace(strings.TrimPrefix(cells[0], "|")))
		if err != nil {
			continue
		}
		articleCell := cells[2]
		qid, article := "", ""
		if match := rowLink.FindStringSubmatch(articleCell); match != nil {
			qid, article = match[1], strings.TrimSpace(match[2])
		} else if match := genericLink.FindStringSubmatch(articleCell); match != nil {
			article = strings.TrimSpace(match[2])
		}
		if article == "" {
			continue
		}
		entry := Entry{
			Rank:      rank,
			QID:       qid,
			Article:   article,
			Priority:  1,
			QueueRank: rank,
			Origin:    "popular",
			Largest:   cells[7],
			Status:    StatusPending,
		}
		selectSource(&entry)
		entries = append(entries, entry)
	}
	if err := scanner.Err(); err != nil {
		return nil, fmt.Errorf("read wikitable: %w", err)
	}
	sort.SliceStable(entries, func(i, j int) bool { return entries[i].Rank < entries[j].Rank })
	return entries, nil
}

func selectSource(entry *Entry) {
	type candidate struct {
		title string
		chars int
	}
	found := map[string]candidate{}
	for _, match := range largestLink.FindAllStringSubmatch(entry.Largest, -1) {
		lang, title, chars := match[1], match[2], parseChars(match[4])
		if !isPreferred(lang) {
			continue
		}
		current, ok := found[lang]
		if !ok || chars > current.chars {
			found[lang] = candidate{title: title, chars: chars}
		}
	}
	bestLang, bestChars, bestTitle := "", -1, ""
	for _, lang := range PreferredLanguages {
		item, ok := found[lang]
		if ok && item.chars > bestChars {
			bestLang, bestChars, bestTitle = lang, item.chars, item.title
		}
	}
	if bestLang == "" {
		entry.PreferredLang, entry.SourceTitle, entry.SourceChars, entry.SourceURL = "", "", 0, ""
		entry.Status = StatusUnsupported
		return
	}
	entry.PreferredLang = bestLang
	entry.SourceTitle = bestTitle
	entry.SourceChars = bestChars
	entry.SourceURL = sourceURL(bestLang, bestTitle)
}

func isPreferred(lang string) bool {
	for _, item := range PreferredLanguages {
		if item == lang {
			return true
		}
	}
	return false
}

func parseChars(value string) int {
	number, err := strconv.Atoi(strings.ReplaceAll(value, ",", ""))
	if err != nil {
		return 0
	}
	return number
}

func ResolveSource(entry *Entry, title string) {
	entry.SourceTitle = title
	entry.SourceURL = sourceURL(entry.PreferredLang, title)
	entry.SourceChars = 0
}

func sourceURL(lang, title string) string {
	page := strings.ReplaceAll(title, " ", "_")
	return fmt.Sprintf("https://%s.wikipedia.org/wiki/%s", lang, url.PathEscape(page))
}

// LoadCSV reads a previously created dataset.
func LoadCSV(path string) ([]Entry, error) {
	file, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer file.Close()
	reader := csv.NewReader(file)
	reader.FieldsPerRecord = -1
	records, err := reader.ReadAll()
	if err != nil {
		return nil, fmt.Errorf("read dataset: %w", err)
	}
	if len(records) == 0 {
		return nil, errors.New("dataset has no header")
	}
	index := map[string]int{}
	for position, name := range records[0] {
		index[name] = position
	}
	for _, name := range requiredHeader {
		if _, ok := index[name]; !ok {
			return nil, fmt.Errorf("dataset header is missing %q", name)
		}
	}
	entries := make([]Entry, 0, len(records)-1)
	for _, record := range records[1:] {
		value := func(name string) string {
			position, ok := index[name]
			if !ok || position >= len(record) {
				return ""
			}
			return record[position]
		}
		rank, _ := strconv.Atoi(value("rank"))
		priority, _ := strconv.Atoi(value("priority"))
		queueRank, _ := strconv.Atoi(value("queue_rank"))
		chars, _ := strconv.Atoi(value("source_chars"))
		attempts, _ := strconv.Atoi(value("attempts"))
		entry := Entry{
			Rank:          rank,
			QID:           value("qid"),
			Article:       value("article"),
			Priority:      priority,
			QueueRank:     queueRank,
			Origin:        value("origin"),
			PreferredLang: value("preferred_lang"),
			SourceTitle:   value("source_title"),
			SourceChars:   chars,
			SourceURL:     value("source_url"),
			Largest:       value("largest"),
			Status:        value("status"),
			Attempts:      attempts,
			Job:           value("job"),
			Receipt:       value("receipt"),
			StartedAt:     value("started_at"),
			FinishedAt:    value("finished_at"),
			LastModel:     value("last_model"),
			LastError:     value("last_error"),
		}
		if entry.Status == "" {
			entry.Status = StatusPending
		}
		if entry.Origin == "" {
			entry.Priority = 1
			entry.QueueRank = entry.Rank
			entry.Origin = "popular"
		}
		entries = append(entries, entry)
	}
	Sort(entries)
	return entries, nil
}

// SaveCSV writes the dataset atomically with a temporary file in the same
// directory, so a cron interruption cannot leave a partially written dataset.
func SaveCSV(path string, entries []Entry) error {
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return err
	}
	temp, err := os.CreateTemp(filepath.Dir(path), ".popular-articles-*.csv")
	if err != nil {
		return err
	}
	tempName := temp.Name()
	defer os.Remove(tempName)
	writer := csv.NewWriter(temp)
	if err := writer.Write(csvHeader); err != nil {
		temp.Close()
		return err
	}
	for _, entry := range entries {
		record := []string{
			strconv.Itoa(entry.Rank),
			entry.QID,
			entry.Article,
			strconv.Itoa(entry.Priority),
			strconv.Itoa(entry.QueueRank),
			entry.Origin,
			entry.PreferredLang,
			entry.SourceTitle,
			strconv.Itoa(entry.SourceChars),
			entry.SourceURL,
			entry.Largest,
			entry.Status,
			strconv.Itoa(entry.Attempts),
			entry.Job,
			entry.Receipt,
			entry.StartedAt,
			entry.FinishedAt,
			entry.LastModel,
			entry.LastError,
		}
		if err := writer.Write(record); err != nil {
			temp.Close()
			return err
		}
	}
	writer.Flush()
	if err := writer.Error(); err != nil {
		temp.Close()
		return err
	}
	if err := temp.Sync(); err != nil {
		temp.Close()
		return err
	}
	if err := temp.Close(); err != nil {
		return err
	}
	return os.Rename(tempName, path)
}

// InitDataset parses the wikitable and merges execution state from an existing
// dataset. Rows removed from the source table are retained as retired history.
func InitDataset(wikiPath, datasetPath string) ([]Entry, error) {
	file, err := os.Open(wikiPath)
	if err != nil {
		return nil, err
	}
	fresh, err := ParseWiki(file)
	file.Close()
	if err != nil {
		return nil, err
	}
	var old []Entry
	if _, err := os.Stat(datasetPath); err == nil {
		old, err = LoadCSV(datasetPath)
		if err != nil {
			return nil, err
		}
	}
	merged := Merge(old, fresh)
	if err := SaveCSV(datasetPath, merged); err != nil {
		return nil, err
	}
	return merged, nil
}

// Merge preserves execution history while refreshing article/source metadata.
func Merge(old, fresh []Entry) []Entry {
	previous := make(map[string]Entry, len(old))
	for _, entry := range old {
		previous[key(entry)] = entry
	}
	seen := make(map[string]bool, len(fresh))
	for i := range fresh {
		rowKey := key(fresh[i])
		seen[rowKey] = true
		entry, ok := previous[rowKey]
		if !ok {
			if fresh[i].Origin == "" {
				fresh[i].Priority = 1
				fresh[i].QueueRank = fresh[i].Rank
				fresh[i].Origin = "popular"
			}
			if fresh[i].PreferredLang == "" {
				fresh[i].Status = StatusUnsupported
			}
			continue
		}
		fresh[i].Status = entry.Status
		fresh[i].Attempts = entry.Attempts
		fresh[i].Job = entry.Job
		fresh[i].Receipt = entry.Receipt
		fresh[i].StartedAt = entry.StartedAt
		fresh[i].FinishedAt = entry.FinishedAt
		fresh[i].LastModel = entry.LastModel
		fresh[i].LastError = entry.LastError
		fresh[i].Priority = entry.Priority
		fresh[i].QueueRank = entry.QueueRank
		fresh[i].Origin = entry.Origin
		if fresh[i].Origin == "" {
			fresh[i].Priority = 1
			fresh[i].QueueRank = fresh[i].Rank
			fresh[i].Origin = "popular"
		}
		if fresh[i].Status == "" {
			fresh[i].Status = StatusPending
		}
		if fresh[i].Status == StatusUnsupported && fresh[i].PreferredLang != "" {
			fresh[i].Status = StatusPending
		}
		if fresh[i].PreferredLang == "" &&
			fresh[i].Status != StatusDone &&
			fresh[i].Status != StatusRetired {
			fresh[i].Status = StatusUnsupported
		}
	}
	for _, entry := range old {
		if seen[key(entry)] {
			continue
		}
		entry.Status = StatusRetired
		entry.LastError = "not present in current popular-articles.wiki"
		if entry.Origin == "" {
			entry.Priority = 1
			entry.QueueRank = entry.Rank
			entry.Origin = "popular"
		}
		fresh = append(fresh, entry)
	}
	Sort(fresh)
	return fresh
}

func key(entry Entry) string {
	if entry.QID != "" {
		return entry.QID
	}
	return fmt.Sprintf("rank:%d", entry.Rank)
}

// ParseAbsent reads the `#[[d:QID|label]]` list in absent.txt.
func ParseAbsent(r io.Reader) ([]AbsentEntry, error) {
	scanner := bufio.NewScanner(r)
	scanner.Buffer(make([]byte, 64*1024), 1024*1024)
	var entries []AbsentEntry
	rank := 0
	for scanner.Scan() {
		match := absentLink.FindStringSubmatch(strings.TrimSuffix(scanner.Text(), "\r"))
		if match == nil {
			continue
		}
		label := strings.TrimSpace(match[2])
		if label == "" {
			continue
		}
		rank++
		entries = append(entries, AbsentEntry{Rank: rank, QID: match[1], Label: label})
	}
	if err := scanner.Err(); err != nil {
		return nil, fmt.Errorf("read absent list: %w", err)
	}
	return entries, nil
}

// ApplyPriorities puts absent.txt QIDs first, in file order, and fills an
// English source for absent entries that the popular table could not source.
// englishTitles overrides labels that are redirects or missing (for example
// Nematoda -> Nematode). Existing execution state is never reset.
func ApplyPriorities(entries []Entry, absent []AbsentEntry, englishTitles map[string]string) bool {
	byQID := make(map[string]AbsentEntry, len(absent))
	for _, item := range absent {
		byQID[item.QID] = item
	}
	changed := false
	for i := range entries {
		entry := &entries[i]
		beforePriority, beforeQueue, beforeOrigin := entry.Priority, entry.QueueRank, entry.Origin
		beforeStatus, beforeLanguage := entry.Status, entry.PreferredLang
		beforeTitle, beforeURL, beforeChars := entry.SourceTitle, entry.SourceURL, entry.SourceChars
		// Re-select stale cached sources only before a job has been attempted.
		if entry.Status == StatusPending && entry.Attempts == 0 && entry.Job == "" &&
			entry.Receipt == "" && entry.PreferredLang != "" && !isPreferred(entry.PreferredLang) {
			selectSource(entry)
		}
		if item, ok := byQID[entry.QID]; ok {
			entry.Priority = 0
			entry.QueueRank = item.Rank
			entry.Origin = "absent"
			if entry.Status != StatusRunning &&
				entry.PreferredLang == "" &&
				(entry.Status == StatusUnsupported || entry.Status == StatusPending || entry.Status == "") {
				title := englishTitles[entry.QID]
				if title == "" {
					title = item.Label
				}
				if !looksLikeQID(title) {
					entry.PreferredLang = "en"
					entry.SourceTitle = title
					entry.SourceChars = 0
					entry.SourceURL = sourceURL("en", title)
					if entry.Status == StatusUnsupported || entry.Status == "" {
						entry.Status = StatusPending
					}
				}
			}
		} else {
			entry.Priority = 1
			entry.QueueRank = entry.Rank
			entry.Origin = "popular"
		}
		if entry.Priority != beforePriority || entry.QueueRank != beforeQueue || entry.Origin != beforeOrigin ||
			entry.Status != beforeStatus || entry.PreferredLang != beforeLanguage ||
			entry.SourceTitle != beforeTitle || entry.SourceURL != beforeURL || entry.SourceChars != beforeChars {
			changed = true
		}
	}
	Sort(entries)
	return changed
}

func looksLikeQID(value string) bool {
	if len(value) < 2 || value[0] != 'Q' {
		return false
	}
	for _, r := range value[1:] {
		if r < '0' || r > '9' {
			return false
		}
	}
	return true
}

// Sort orders the queue: absent.txt first, then its file order, then the
// popular table rank.
func Sort(entries []Entry) {
	sort.SliceStable(entries, func(i, j int) bool {
		if entries[i].Priority != entries[j].Priority {
			return entries[i].Priority < entries[j].Priority
		}
		if entries[i].QueueRank != entries[j].QueueRank {
			return entries[i].QueueRank < entries[j].QueueRank
		}
		return entries[i].Rank < entries[j].Rank
	})
}

// Next returns the first pending supported article in queue order.
func Next(entries []Entry) *Entry {
	for i := range entries {
		if entries[i].Status == StatusPending && isPreferred(entries[i].PreferredLang) {
			return &entries[i]
		}
	}
	return nil
}

// Counts returns status totals.
func Counts(entries []Entry) map[string]int {
	counts := map[string]int{}
	for _, entry := range entries {
		counts[entry.Status]++
	}
	return counts
}

// Usable returns the number of rows with a preferred source language.
func Usable(entries []Entry) int {
	total := 0
	for _, entry := range entries {
		if isPreferred(entry.PreferredLang) {
			total++
		}
	}
	return total
}

// JobID returns a unique, human-readable job directory name.
func JobID(entry Entry, now time.Time, attempt int) string {
	base := strings.ToLower(entry.QID)
	if base == "" {
		base = fmt.Sprintf("rank%d", entry.Rank)
	}
	if slug := Slug(entry.Article); slug != "" {
		base += "-" + slug
	}
	if len(base) > 60 {
		base = strings.TrimRight(base[:60], "-")
	}
	return fmt.Sprintf("backlog-%s-%s-a%d", base, now.Format("20060102"), attempt)
}

// Slug makes a short ASCII job-name fragment. It is never used as an article
// title or as translation evidence.
func Slug(value string) string {
	var builder strings.Builder
	lastDash := false
	for _, r := range strings.ToLower(value) {
		switch {
		case r >= 'a' && r <= 'z', r >= '0' && r <= '9':
			builder.WriteRune(r)
			lastDash = false
		default:
			if !lastDash && builder.Len() > 0 {
				builder.WriteByte('-')
				lastDash = true
			}
		}
		if builder.Len() >= 40 {
			break
		}
	}
	return strings.Trim(builder.String(), "-")
}
