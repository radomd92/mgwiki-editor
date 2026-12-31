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
|3||42,383||style="text-align:left"|[[d:Q3|Gamma]]||1||2||3||4||[[ko:Gamma|ko:600,000]] -- [[ja:Gamma|ja:600,000]] -- [[ru:Гамма|ru:500,000]]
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
	if alpha.PreferredLang != "fr" || alpha.SourceChars != 200000 {
		t.Fatalf("Alpha source = %q/%d, want fr/200000", alpha.PreferredLang, alpha.SourceChars)
	}
	if alpha.SourceTitle != "Alpha" {
		t.Fatalf("Alpha source title = %q", alpha.SourceTitle)
	}
	if !strings.Contains(alpha.SourceURL, "fr.wikipedia.org/wiki/") {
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
		t.Fatalf("Delta source = %q/%d, want en/200000", delta.PreferredLang, delta.SourceChars)
	}
}

func TestSourceLanguageOrderAndNames(t *testing.T) {
	want := []string{"en", "fr", "es"}
	if strings.Join(PreferredLanguages, ",") != strings.Join(want, ",") {
		t.Fatalf("source languages = %v, want %v", PreferredLanguages, want)
	}
	if len(LanguageNames) != len(want) || LanguageNames["es"] != "Spanish" {
		t.Fatalf("language names = %v", LanguageNames)
	}
	for i, lang := range want {
		if LanguageNames[lang] == "" {
			t.Fatalf("missing language name for %s", lang)
		}
		entry := Entry{}
		for j := len(want) - 1; j >= i; j-- {
			entry.Largest += "[[" + want[j] + ":Alpha|" + want[j] + ":100]] "
		}
		selectSource(&entry)
		if entry.PreferredLang != lang {
			t.Fatalf("equal-size sources %q: got %s, want %s", entry.Largest, entry.PreferredLang, lang)
		}
	}
	for _, lang := range []string{"pt", "de", "zh", "ko", "ja", "ar"} {
		entry := Entry{Largest: "[[" + lang + ":Alpha|" + lang + ":999,999]]"}
		selectSource(&entry)
		if entry.Status != StatusUnsupported || entry.PreferredLang != "" {
			t.Fatalf("removed source language selected: %#v", entry)
		}
	}
}

func TestRefreshRemovedLanguages(t *testing.T) {
	entries := []Entry{
		{Rank: 1, Status: StatusPending, PreferredLang: "pt", SourceTitle: "Old", SourceURL: "old", SourceChars: 20, Largest: "[[pt:Old|pt:20]]"},
		{Rank: 2, Status: StatusPending, PreferredLang: "de", Largest: "[[de:Alt|de:90]] [[fr:Un|fr:30]] [[es:Uno|es:40]]"},
		{Rank: 3, Status: StatusDone, PreferredLang: "pt", Receipt: "receipt.json"},
	}
	if Next(entries) != nil || !ApplyPriorities(entries, nil, nil) {
		t.Fatal("stale sources dispatchable or refresh skipped")
	}
	if e := entries[0]; e.Status != StatusUnsupported || e.SourceTitle != "" || e.SourceURL != "" || e.SourceChars != 0 || e.PreferredLang != "" {
		t.Fatalf("stale selection: %#v", e)
	}
	if e := Next(entries); e == nil || e.PreferredLang != "es" || e.SourceTitle != "Uno" {
		t.Fatalf("wrong replacement: %#v", e)
	}
	if entries[2].PreferredLang != "pt" || entries[2].Receipt != "receipt.json" || ApplyPriorities(entries, nil, nil) {
		t.Fatal("history changed or refresh not idempotent")
	}
}

func TestParseAbsent(t *testing.T) {
	items, err := ParseAbsent(strings.NewReader(`===mg [[:w:Malagasy language|Malagasy]]===
#[[d:Q2|Beta]]
#[[d:Q3|Q3]]
`))
	if err != nil {
		t.Fatal(err)
	}
	if len(items) != 2 || items[0].QID != "Q2" || items[0].Rank != 1 || items[1].Label != "Q3" {
		t.Fatalf("unexpected absent list: %#v", items)
	}
}

func TestApplyPrioritiesPutsAbsentFirstAndFillsEnglishSource(t *testing.T) {
	entries := []Entry{
		{Rank: 1, QID: "Q1", Article: "Alpha", Priority: 1, QueueRank: 1, Origin: "popular", PreferredLang: "en", Status: StatusPending},
		{Rank: 2, QID: "Q2", Article: "Beta", Priority: 1, QueueRank: 2, Origin: "popular", Status: StatusUnsupported},
		{Rank: 3, QID: "Q3", Article: "Gamma", Priority: 1, QueueRank: 3, Origin: "popular", Status: StatusUnsupported},
	}
	absent := []AbsentEntry{
		{Rank: 1, QID: "Q3", Label: "Q3"},
		{Rank: 2, QID: "Q2", Label: "Beta"},
	}
	changed := ApplyPriorities(entries, absent, map[string]string{"Q3": "Mollusca"})
	if !changed {
		t.Fatal("expected changes")
	}
	if entries[0].QID != "Q3" || entries[0].Priority != 0 || entries[0].QueueRank != 1 {
		t.Fatalf("first entry = %#v", entries[0])
	}
	if entries[0].PreferredLang != "en" || entries[0].SourceTitle != "Mollusca" || entries[0].Status != StatusPending {
		t.Fatalf("Q3 source = %#v", entries[0])
	}
	if entries[1].QID != "Q2" || entries[1].PreferredLang != "en" || entries[1].SourceTitle != "Beta" {
		t.Fatalf("Q2 source = %#v", entries[1])
	}
	if entries[2].QID != "Q1" || entries[2].Priority != 1 || entries[2].Origin != "popular" {
		t.Fatalf("popular entry = %#v", entries[2])
	}
	if next := Next(entries); next == nil || next.QID != "Q3" {
		t.Fatalf("Next = %#v", next)
	}
}

func TestApplyPrioritiesPreservesExecutedState(t *testing.T) {
	entries := []Entry{
		{Rank: 1, QID: "Q1", Article: "Alpha", Origin: "popular", Status: StatusDone, PreferredLang: "en", Job: "runs/old", Receipt: "runs/old/receipt.json"},
	}
	absent := []AbsentEntry{{Rank: 1, QID: "Q1", Label: "Alpha"}}
	ApplyPriorities(entries, absent, nil)
	if entries[0].Status != StatusDone || entries[0].Job != "runs/old" || entries[0].Receipt == "" {
		t.Fatalf("execution state changed: %#v", entries[0])
	}
	if entries[0].Origin != "absent" || entries[0].Priority != 0 {
		t.Fatalf("priority not applied: %#v", entries[0])
	}
}

func TestLoadCSVOldSchemaDefaultsToPopularPriority(t *testing.T) {
	directory := t.TempDir()
	path := filepath.Join(directory, "old.csv")
	body := `rank,qid,article,preferred_lang,source_title,source_chars,source_url,largest,status,attempts,job,receipt,started_at,finished_at,last_model,last_error
1,Q1,Alpha,en,Alpha,100,https://en.wikipedia.org/wiki/Alpha,"[[en:Alpha|en:100]]",pending,0,,,,,,
`
	if err := os.WriteFile(path, []byte(body), 0o644); err != nil {
		t.Fatal(err)
	}
	entries, err := LoadCSV(path)
	if err != nil {
		t.Fatal(err)
	}
	if entries[0].Priority != 1 || entries[0].QueueRank != 1 || entries[0].Origin != "popular" {
		t.Fatalf("old schema defaults = %#v", entries[0])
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
