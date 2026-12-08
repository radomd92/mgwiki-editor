package backlog

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

const sampleWiki = `==Popular Articles==
{|class="wikitable sortable"
|-
! ? !! Average Size !! Article Name !! Absent !! Stubs !! Articles !! Long Art. !! Largest Articles
|-
|1||47,928||style="text-align:left"|[[d:Q1|Alpha]]||1||2||3||4||[[de:Alpha|de:999,999]] -- [[fr:Alpha|fr:200,000]] -- [[zh:阿尔法|zh:300,000]] -- [[ar:ألفا|ar:300,000]]
|-
|2||45,650||style="text-align:left"|[[d:Q2|Beta]]||1||2||3||4||[[en:Beta|en:500,000]] -- [[fr:Bêta|fr:500,000]]
|-
|3||42,383||style="text-align:left"|[[d:Q3|Gamma]]||1||2||3||4||[[de:Gamma|de:600,000]] -- [[ru:Гамма|ru:500,000]]
|-
|4||39,546||style="text-align:left"|[[d:Q4|Delta]]||1||2||3||4||[[zh-yue:Delta|zh-yue:900,000]] -- [[zh:德尔塔|zh:100,000]] -- [[en:Delta|en:200,000]]
|-
|}
`

func TestParseWikiSelectsPreferredLargestSource(t *testing.T) {
	entries, err := ParseWiki(strings.NewReader(sampleWiki))
	if err != nil {
		t.Fatal(err)
	}
	if len(entries) != 4 {
		t.Fatalf("got %d entries, want 4", len(entries))
	}
	alpha := entries[0]
	if alpha.PreferredLang != "zh" || alpha.SourceChars != 300000 {
		t.Fatalf("Alpha source = %q/%d, want zh/300000 (tie broken by preference order)", alpha.PreferredLang, alpha.SourceChars)
	}
	if alpha.SourceTitle != "阿尔法" {
		t.Fatalf("Alpha source title = %q", alpha.SourceTitle)
	}
	if !strings.Contains(alpha.SourceURL, "zh.wikipedia.org/wiki/") {
		t.Fatalf("unexpected source URL %q", alpha.SourceURL)
	}
	beta := entries[1]
	if beta.PreferredLang != "en" || beta.SourceChars != 500000 {
		t.Fatalf("Beta source = %q/%d, want en/500000", beta.PreferredLang, beta.SourceChars)
	}
	if entries[2].Status != StatusUnsupported {
		t.Fatalf("Gamma status = %q, want unsupported", entries[2].Status)
	}
	delta := entries[3]
	if delta.PreferredLang != "en" || delta.SourceChars != 200000 {
		t.Fatalf("Delta source = %q/%d, want en/200000 (zh-yue is not standard zh)", delta.PreferredLang, delta.SourceChars)
	}
}

func TestNextSkipsUnsupportedAndFinished(t *testing.T) {
	entries := []Entry{
		{Rank: 1, QID: "Q1", Status: StatusUnsupported},
		{Rank: 2, QID: "Q2", Status: StatusDone},
		{Rank: 3, QID: "Q3", PreferredLang: "en", Status: StatusPending},
		{Rank: 4, QID: "Q4", PreferredLang: "fr", Status: StatusPending},
	}
	next := Next(entries)
	if next == nil || next.QID != "Q3" {
		t.Fatalf("Next = %#v, want Q3", next)
	}
}

func TestMergePreservesHistoryAndRetiresRemovedRows(t *testing.T) {
	old := []Entry{
		{Rank: 1, QID: "Q1", Article: "Alpha", Status: StatusDone, Attempts: 2, Job: "runs/backlog-q1", Receipt: "runs/backlog-q1/receipt.json"},
		{Rank: 9, QID: "Q9", Article: "Old", Status: StatusFailed, Attempts: 1},
	}
	fresh := []Entry{
		{Rank: 1, QID: "Q1", Article: "Alpha", PreferredLang: "en", Status: StatusPending},
		{Rank: 2, QID: "Q2", Article: "Beta", PreferredLang: "", Status: StatusPending},
	}
	merged := Merge(old, fresh)
	if len(merged) != 3 {
		t.Fatalf("got %d rows, want 3", len(merged))
	}
	if merged[0].Status != StatusDone || merged[0].Attempts != 2 || merged[0].Receipt == "" {
		t.Fatalf("history not preserved: %#v", merged[0])
	}
	if merged[1].Status != StatusUnsupported {
		t.Fatalf("Q2 status = %q, want unsupported", merged[1].Status)
	}
	if merged[2].QID != "Q9" || merged[2].Status != StatusRetired {
		t.Fatalf("removed row not retired: %#v", merged[2])
	}
}

func TestMergeReactivatesPreviouslyUnsupportedRow(t *testing.T) {
	old := []Entry{{Rank: 1, QID: "Q1", Status: StatusUnsupported}}
	fresh := []Entry{{Rank: 1, QID: "Q1", Article: "Alpha", PreferredLang: "fr", Status: StatusPending}}
	merged := Merge(old, fresh)
	if merged[0].Status != StatusPending {
		t.Fatalf("status = %q, want pending after a source language became available", merged[0].Status)
	}
}

func TestCSVRoundTrip(t *testing.T) {
	directory := t.TempDir()
	path := filepath.Join(directory, "dataset.csv")
	entries := []Entry{{
		Rank:          1,
		QID:           "Q1",
		Article:       `Alpha, "quoted"`,
		PreferredLang: "en",
		SourceTitle:   "Alpha (disambiguation)",
		SourceChars:   123456,
		SourceURL:     "https://en.wikipedia.org/wiki/Alpha",
		Largest:       `[[en:Alpha (disambiguation)|en:123,456]] -- [[fr:Alpha|fr:12,345]]`,
		Status:        StatusPending,
		Attempts:      0,
	}}
	if err := SaveCSV(path, entries); err != nil {
		t.Fatal(err)
	}
	loaded, err := LoadCSV(path)
	if err != nil {
		t.Fatal(err)
	}
	if len(loaded) != 1 {
		t.Fatalf("got %d rows, want 1", len(loaded))
	}
	got := loaded[0]
	if got.Article != entries[0].Article || got.Largest != entries[0].Largest || got.SourceChars != 123456 {
		t.Fatalf("round trip mismatch: %#v", got)
	}
	data, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(string(data), "preferred_lang") {
		t.Fatal("header missing")
	}
}

func TestJobIDAndSlug(t *testing.T) {
	entry := Entry{Rank: 1, QID: "Q30", Article: "United States"}
	now := time.Date(2026, 12, 8, 0, 0, 0, 0, time.UTC)
	if got := JobID(entry, now, 1); got != "backlog-q30-united-states-20261208-a1" {
		t.Fatalf("JobID = %q", got)
	}
	if got := Slug("People's Republic of China"); got != "people-s-republic-of-china" {
		t.Fatalf("Slug = %q", got)
	}
}

func TestCountsAndUsable(t *testing.T) {
	entries := []Entry{
		{Status: StatusPending, PreferredLang: "en"},
		{Status: StatusPending},
		{Status: StatusDone, PreferredLang: "fr"},
	}
	if got := Usable(entries); got != 2 {
		t.Fatalf("Usable = %d, want 2", got)
	}
	counts := Counts(entries)
	if counts[StatusPending] != 2 || counts[StatusDone] != 1 {
		t.Fatalf("counts = %#v", counts)
	}
}
