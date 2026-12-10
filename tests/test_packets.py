"""Offline packet/reader/source-planning contracts; no live services or editorial claims."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from mgwiki_editor import cli
from mgwiki_editor.core import GuardError, digest, lint_wikitext, read_json, write_json
from mgwiki_editor.packets import (
    MARKER_PREFIX,
    pack_section,
    plan_sources,
    protect_citations,
    restore_section,
)
from mgwiki_editor.readers import lossless_reader


@pytest.fixture
def job(tmp_path: Path) -> Path:
    directory = tmp_path / "job"
    directory.mkdir()
    (directory / "source.wiki").write_bytes(
        (
            "Lead Ω.  \r\n<ref name=book group=n>Explanatory note. "
            "{{cite book |title=Títle |author=Author |isbn=978-0 |custom=Keep "
            "|archive-url=https://example.invalid/archive |archive-date=2020-01-01}}"
            " More note.</ref>\r\n== Body ==\r\n"
            "Body.<ref>{{lien web|titre=Original|url=https://example.invalid/}}</ref>\r\n"
            "== References ==\r\n<references /><references group=n />  "
        ).encode()
    )
    (directory / "source-fr.wiki").write_bytes(
        "Introduction différente.\r\n== Body ==\r\nAjout distinct.\r\n"
        "== Bibliographie ==\r\nŒuvre.  ".encode()
    )
    (directory / "draft.wiki").write_bytes(b"Existing draft must survive.")
    write_json(directory / "review.json", {"checked": False})
    return directory


@pytest.mark.parametrize("chunk_chars", [80, 600, 1200])
@pytest.mark.parametrize(
    "text",
    [
        "",
        "No newline  ",
        "\r\n\n",
        "é Ω 😀\r\nUnchanged \t\r\nLast  ",
        'a"\\\t\x00' * 900 + "\r\n" + "Ω" * 3000,
        "Ω\x85\u2028\u2029" * 80,
    ],
)
def test_reader_exact_roundtrip_and_bounded_chunks(text: str, chunk_chars: int) -> None:
    rows = [json.loads(line) for line in lossless_reader(text, chunk_chars).splitlines()]
    assert "".join(row["text"] for row in rows).encode("utf-8") == text.encode("utf-8")
    offset = 0
    for row in rows:
        assert row["offset"] == offset
        assert len(json.dumps(row["text"], ensure_ascii=False)) - 2 <= chunk_chars
        assert row["text"] == text[offset : offset + len(row["text"])]
        offset += len(row["text"])
    assert [row["line"] for row in rows] == sorted(row["line"] for row in rows)


@pytest.mark.parametrize("chunk_chars", [0, 79, 1201, True, None, "600"])
def test_reader_invalid_chunk_size(chunk_chars) -> None:
    with pytest.raises(GuardError, match="chunk size"):
        lossless_reader("", chunk_chars)


def test_reader_original_line_and_character_offsets() -> None:
    rows = [json.loads(line) for line in lossless_reader("Ω\r\n" + "x" * 90, 80).splitlines()]
    assert rows == [
        {"line": 1, "offset": 0, "text": "Ω\r\n"},
        {"line": 2, "offset": 3, "text": "x" * 80},
        {"line": 2, "offset": 83, "text": "x" * 10},
    ]


def test_packet_restore_exact_bytes_and_prose_changes_only(job: Path) -> None:
    source = (job / "source.wiki").read_bytes()
    before = {p.name: p.read_bytes() for p in job.iterdir()}
    result = pack_section(job, "source.wiki", job / "packet")
    manifest = read_json(job / "packet/packet.json")
    worker = (job / "packet/worker.wiki").read_bytes()
    assert result["protected_citations"] == 2
    assert b"archive-url" not in worker
    assert b"Explanatory note." in worker and b"More note." in worker
    assert b"<ref name=book group=n>" in worker
    reader = [json.loads(line) for line in (job / "packet/reader.jsonl").read_bytes().splitlines()]
    assert "".join(row["text"] for row in reader).encode("utf-8") == worker
    for row in manifest["protected"]:
        assert digest(row["raw"].encode("utf-8")) == row["sha256"]
    (job / "translated.wiki").write_bytes(worker)
    report = restore_section(job, "packet/packet.json", "translated.wiki", job / "roundtrip")
    assert (job / "roundtrip/section.wiki").read_bytes() == source
    assert report["editorial_review"] == "pending"
    assert report["restored_sha256"] == digest(source)
    translated = worker.replace(b"Explanatory note.", b"Fanazavana.")
    (job / "translated.wiki").write_bytes(translated)
    restore_section(job, "packet/packet.json", "translated.wiki", job / "candidate")
    assert (job / "candidate/section.wiki").read_bytes() == source.replace(
        b"Explanatory note.",
        b"Fanazavana.",
    )
    assert all((job / name).read_bytes() == value for name, value in before.items())


@pytest.mark.parametrize(
    "text",
    [
        "<ref>A prose note. {{citation|Quoted words|titre=Title}} More words.</ref>",
        "{{cite book|title=Book|quote=Quoted material needing review}}",
        "{{ouvrage|titre=Book|extrait=Visible passage}}",
        "{{citation|titre=Title|texte=Visible quotation}}",
        "{{cite book|title=Book|note=Visible explanation}}",
        "{{cite book|title=Book|postscript=Visible explanation}}",
        "{{citation|1=Quotation}}",
        "{{unfamiliar|title=Do not guess}}",
        "{{cite book|author=No identifiable work}}",
        "<nowiki>{{cite web|title=Literal}}</nowiki>",
        "<code>{{cite web|url=https://example.invalid/}}</code>",
        "<!-- {{cite book|title=Comment}} -->",
        "<ref name=x /> [[File:Image.svg|Caption]] /ɑ̃/ {{IPA|/ɑ̃/}}",
    ],
)
def test_notes_quotes_unknown_and_literal_markup_stay_visible(text: str) -> None:
    assert protect_citations(text) == (text, [])


def test_nested_citations_duplicates_and_deterministic_markers() -> None:
    text = "{{Box|body={{cite_book|title={{lang|fr|Titre}}}}}}" * 2
    worker, records = protect_citations(text)
    assert len(records) == 2
    assert records[0]["marker"] != records[1]["marker"]
    assert "{{Box|body=" in worker
    for row in records:
        worker = worker.replace(row["marker"], row["raw"])
    assert worker == text
    assert protect_citations(text) == protect_citations(text)


def test_source_reserved_prefix_rejected_before_writes(job: Path) -> None:
    (job / "source.wiki").write_text(MARKER_PREFIX + "anything", encoding="utf-8")
    with pytest.raises(GuardError, match="reserved"):
        pack_section(job, "source.wiki", job / "packet")
    assert not (job / "packet").exists()


@pytest.mark.parametrize("corruption", ["missing", "duplicate", "unknown", "malformed"])
def test_restore_rejects_marker_corruption_without_outputs(job: Path, corruption: str) -> None:
    pack_section(job, "source.wiki", job / "packet")
    worker = (job / "packet/worker.wiki").read_bytes().decode("utf-8")
    marker = read_json(job / "packet/packet.json")["protected"][0]["marker"]
    if corruption == "missing":
        worker = worker.replace(marker, "")
    elif corruption == "duplicate":
        worker += marker
    elif corruption == "unknown":
        worker += MARKER_PREFIX + "0000000000000000-100⟧"
    else:
        worker += MARKER_PREFIX + "broken⟧"
    (job / "translated.wiki").write_bytes(worker.encode("utf-8"))
    with pytest.raises(GuardError, match="marker"):
        restore_section(job, "packet/packet.json", "translated.wiki", job / "candidate")
    assert not (job / "candidate").exists()


@pytest.mark.parametrize(
    "change",
    ["source", "raw", "hash", "worker", "size", "kind", "shape", "schema"],
)
def test_restore_rejects_changed_inputs_or_manifest(job: Path, change: str) -> None:
    pack_section(job, "source.wiki", job / "packet")
    (job / "translated.wiki").write_bytes((job / "packet/worker.wiki").read_bytes())
    manifest = read_json(job / "packet/packet.json")
    if change == "source":
        (job / "source.wiki").write_bytes(b"Changed source.")
    elif change == "raw":
        manifest["protected"][0]["raw"] = "Forged metadata"
    elif change == "hash":
        manifest["source_sha256"] = "0" * 64
    elif change == "worker":
        manifest["worker_sha256"] = "0" * 64
    elif change == "size":
        manifest["chunk_chars"] = True
    elif change == "kind":
        manifest["kind"] = "other"
    elif change == "schema":
        manifest["schema"] = True
    else:
        manifest = []
    write_json(job / "packet/packet.json", manifest)
    with pytest.raises(GuardError):
        restore_section(job, "packet/packet.json", "translated.wiki", job / "candidate")
    assert not (job / "candidate").exists()


def test_no_citation_packet_roundtrip_and_invalid_size(job: Path) -> None:
    (job / "plain.wiki").write_bytes(b"Plain note.\r\n ")
    pack_section(job, "plain.wiki", job / "plain-packet")
    restore_section(job, "plain-packet/packet.json", "plain-packet/worker.wiki", job / "plain-out")
    assert (job / "plain-out/section.wiki").read_bytes() == (job / "plain.wiki").read_bytes()
    with pytest.raises(GuardError, match="chunk size"):
        pack_section(job, "plain.wiki", job / "bad-packet", chunk_chars=0)
    assert not (job / "bad-packet").exists()


def run_operation(job: Path, operation: str, output: Path) -> dict:
    if operation == "pack":
        return pack_section(job, "source.wiki", output)
    if operation == "restore":
        return restore_section(job, "packet/packet.json", "packet/worker.wiki", output)
    return plan_sources(job, "source-fr.wiki", output)


@pytest.mark.parametrize("operation", ["pack", "restore", "sources"])
@pytest.mark.parametrize("artifact", ["proposal.json", "receipt.json"])
def test_frozen_job_never_modified(job: Path, operation: str, artifact: str) -> None:
    pack_section(job, "source.wiki", job / "packet")
    write_json(job / artifact, {"status": "unconfirmed"})
    before = {p.relative_to(job): p.read_bytes() for p in job.rglob("*") if p.is_file()}
    with pytest.raises(GuardError, match="fresh job"):
        run_operation(job, operation, job / "candidate")
    assert {p.relative_to(job): p.read_bytes() for p in job.rglob("*") if p.is_file()} == before


@pytest.mark.parametrize("operation", ["pack", "restore", "sources"])
@pytest.mark.parametrize(
    "unsafe",
    ["outside", "traversal", "root", "existing", "symlink", "parent"],
)
def test_outputs_fail_closed(job: Path, operation: str, unsafe: str) -> None:
    pack_section(job, "source.wiki", job / "packet")
    output = job / "candidate"
    if unsafe == "outside":
        output = job.parent / "outside"
    elif unsafe == "traversal":
        output = job / ".." / "outside"
    elif unsafe == "root":
        output = job
    elif unsafe == "existing":
        output.mkdir()
    elif unsafe == "symlink":
        output.symlink_to(job / "missing", target_is_directory=True)
    elif unsafe == "parent":
        (job / "link").symlink_to(job / "packet", target_is_directory=True)
        output = job / "link" / "candidate"
    with pytest.raises(GuardError):
        run_operation(job, operation, output)
    assert not (job.parent / "outside").exists()
    assert not (job / "missing").exists()
    assert not (job / "packet/candidate").exists()


@pytest.mark.parametrize("source", ["../outside.wiki", "/etc/hosts", "escaped.wiki"])
def test_inputs_cannot_escape_job(job: Path, source: str) -> None:
    (job.parent / "outside.wiki").write_bytes(b"Not job evidence")
    (job / "escaped.wiki").symlink_to(job.parent / "outside.wiki")
    with pytest.raises(GuardError):
        pack_section(job, source, job / "packet")
    with pytest.raises(GuardError):
        plan_sources(job, source, job / "alignment")
    assert not (job / "packet").exists()
    assert not (job / "alignment").exists()


def test_source_plan_complete_unreviewed_and_lossless(job: Path) -> None:
    before = {p.name: p.read_bytes() for p in job.iterdir()}
    result = plan_sources(job, "source-fr.wiki", job / "alignment")
    manifest = read_json(job / "alignment/alignment.json")
    assert result["unreviewed"] == result["secondary_sections"] == 3
    for role in ("primary", "secondary"):
        inventory = manifest[role]
        raw = (job / inventory["path"]).read_bytes()
        assert inventory["sha256"] == digest(raw)
        rows = [
            json.loads(line)
            for line in (job / f"alignment/{role}-reader.jsonl").read_bytes().splitlines()
        ]
        assert "".join(row["text"] for row in rows).encode("utf-8") == raw
        assert sum(row["bytes"] for row in inventory["sections"]) == len(raw)
        assert inventory["sections"][0]["start"] == 1
        assert inventory["sections"][-1]["end"] == len(raw.splitlines())
    decisions = manifest["decisions"]
    assert all(row["action"] == "unreviewed" and row["primary_ids"] == [] for row in decisions)
    assert decisions[1]["exact_heading_candidates"] == ["01-body"]
    assert decisions[1]["exact_text_candidates"] == []  # Same heading != same claims.
    assert all((job / name).read_bytes() == value for name, value in before.items())


def test_exact_secondary_match_still_requires_editorial_decision(job: Path) -> None:
    (job / "source-fr.wiki").write_bytes((job / "source.wiki").read_bytes())
    plan_sources(job, "source-fr.wiki", job / "alignment")
    decisions = read_json(job / "alignment/alignment.json")["decisions"]
    assert all(row["exact_text_candidates"] for row in decisions)
    assert all(row["action"] == "unreviewed" for row in decisions)


@pytest.mark.parametrize("case", ["same", "alias", "empty", "level", "size"])
def test_source_plan_invalid_inputs_no_outputs(job: Path, case: str) -> None:
    secondary, options = "source-fr.wiki", {}
    if case == "same":
        secondary = "source.wiki"
    elif case == "alias":
        (job / "alias.wiki").symlink_to(job / "source.wiki")
        secondary = "alias.wiki"
    elif case == "empty":
        (job / secondary).write_bytes(b" \r\n")
    elif case == "level":
        options["level"] = 0
    else:
        options["chunk_chars"] = 0
    with pytest.raises(GuardError):
        plan_sources(job, secondary, job / "alignment", **options)
    assert not (job / "alignment").exists()


def test_packet_paths_survive_job_move(job: Path) -> None:
    pack_section(job, "source.wiki", job / "packet")
    moved = job.parent / "moved"
    job.rename(moved)
    restore_section(moved, "packet/packet.json", "packet/worker.wiki", moved / "candidate")
    assert (moved / "candidate/section.wiki").read_bytes() == (moved / "source.wiki").read_bytes()


@pytest.mark.parametrize(
    "text",
    [
        MARKER_PREFIX + "0000000000000000-1⟧",
        MARKER_PREFIX + "malformed",
        "<nowiki>" + MARKER_PREFIX + "malformed</nowiki>",
        "<math>" + MARKER_PREFIX + "malformed</math>",
    ],
)
def test_unrestored_markers_fail_article_lint(text: str) -> None:
    assert any("Unrestored citation" in error for error in lint_wikitext(text))


def test_offline_cli_directory_outputs_no_second_write(job: Path, monkeypatch, capsys) -> None:
    def forbidden(*args, **kwargs):
        raise AssertionError("Offline commands must not construct Wiki")

    monkeypatch.setattr(cli, "Wiki", forbidden)
    assert (
        cli.main(
            [
                "sources-plan",
                "--job",
                str(job),
                "--secondary",
                "source-fr.wiki",
                "--output",
                str(job / "alignment"),
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["unreviewed"] == 3
    assert (
        cli.main(
            [
                "section-pack",
                "--job",
                str(job),
                "--source",
                "source.wiki",
                "--output",
                str(job / "packet"),
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["protected_citations"] == 2
    assert (
        cli.main(
            [
                "section-restore",
                "--job",
                str(job),
                "--packet",
                "packet/packet.json",
                "--translated",
                "packet/worker.wiki",
                "--output",
                str(job / "candidate"),
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["status"] == "candidate_only"
    before = (job / "candidate/section.wiki").read_bytes()
    assert (
        cli.main(
            [
                "section-restore",
                "--job",
                str(job),
                "--packet",
                "packet/packet.json",
                "--translated",
                "packet/worker.wiki",
                "--output",
                str(job / "candidate"),
            ]
        )
        == 1
    )
    assert (job / "candidate/section.wiki").read_bytes() == before


@pytest.mark.parametrize(
    "command,arguments",
    [
        ("sources-plan", ["--secondary", "source-fr.wiki"]),
        ("section-pack", ["--source", "source.wiki"]),
        (
            "section-restore",
            ["--packet", "packet/packet.json", "--translated", "packet/worker.wiki"],
        ),
    ],
)
@pytest.mark.parametrize("partial", [False, True])
def test_configured_broker_never_falls_back(
    job: Path,
    monkeypatch,
    capsys,
    command: str,
    arguments: list[str],
    partial: bool,
) -> None:
    monkeypatch.setenv("MGWIKI_BROKER_SOCKET", "/nonexistent/broker")
    if partial:
        monkeypatch.delenv("MGWIKI_CAPABILITY_FILE", raising=False)
    else:
        monkeypatch.setenv("MGWIKI_CAPABILITY_FILE", "/nonexistent/capability")
    monkeypatch.setattr(cli, "Wiki", lambda: pytest.fail("No Wiki construction allowed"))
    assert (
        cli.main([command, "--job", str(job), *arguments, "--output", str(job / "candidate")]) == 1
    )
    assert "no fallback" in capsys.readouterr().err
    assert not (job / "candidate").exists()
