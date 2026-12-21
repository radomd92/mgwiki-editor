"""Deterministic daily sample report for one fixed Malagasy user subpage."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import tempfile
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote

from .core import (
    GuardError,
    Wiki,
    digest,
    lint_wikitext,
    now,
    read_json,
    sandbox_title,
    write_json,
)
from .network import PROGRESS_META_PAGE, progress_meta_section
from .sample_score import DEFAULT_SAMPLE
from .sample_score import main as score_main

DESTINATION = sandbox_title("Fandrosoana amin'ny fanoratana ireo lahatsoratra fototra")
MANAGED = "<!-- mgwiki-progress-report:v1 -->"
DIRECTORY = Path("runs/sample-progress")
SECTIONS = (
    ("stubs", "Antsipirihany amin'ireo lahatsoratra vangovango", 10_000),
    ("articles", "Antsipirihany amin'ireo lahatsoratra (10 000–29 999)", 30_000),
    ("longarticles", "Antsipirihany amin'ireo lahatsoratra lava", None),
)
NUMBER = r"(?:[1-9][0-9]{0,2}(?:,[0-9]{3})+|[1-9][0-9]*|0)"
PEER = re.compile(rf"\[\[([a-z0-9-]+):([^\[\]|\r\n]+)\|\1:({NUMBER})\]\]", re.ASCII)


def parse_popular(text: str) -> dict:
    """Accept only the expected 1,000-row Meta table; preserve its reported sizes."""
    lines = text.splitlines()
    if not lines or not re.fullmatch(r"==\s*Popular Articles\s*==", lines[0].strip()):
        raise GuardError("Unexpected Meta section heading.")
    if sum(line.lstrip().startswith("{|") for line in lines) != 1:
        raise GuardError("Expected one Popular Articles table.")
    rows = {}
    for line in lines:
        if not re.match(r"^\|\s*\d", line):
            continue
        cells = line[1:].split("||", 7)
        if len(cells) != 8 or int(cells[0]) != len(rows) + 1:
            raise GuardError("Unexpected Popular Articles row order or shape.")
        match = re.search(r"\[\[d:(Q[1-9][0-9]*)\|[^\]]+\]\]", cells[2])
        if not match or match[1] in rows:
            raise GuardError("Missing or duplicate Popular Articles Wikidata ID.")
        peers = [part.strip() for part in cells[7].strip().split(" -- ")]
        matched = [PEER.fullmatch(part) for part in peers]
        if len(matched) != 4 or not all(matched):
            raise GuardError("Expected four valid comparison editions.")
        parsed = [(m[1], m[2], int(m[3].replace(",", ""))) for m in matched if m]
        if len({lang for lang, _, _ in parsed}) != 4:
            raise GuardError("Duplicate comparison edition.")
        rows[match[1]] = (int(cells[0]), parsed)
    if len(rows) != 1000 or not any(line.strip() == "|}" for line in lines):
        raise GuardError("Incomplete Popular Articles table.")
    return rows


def cache_entry(path: Path) -> tuple[dict, dict]:
    value = read_json(path)
    if (
        value["sha256"] != digest(value["text"].encode())
        or type(value["revision_id"]) is not int
        or value["revision_id"] <= 0
    ):
        raise GuardError("Invalid comparison cache digest or revision.")
    datetime.fromisoformat(value["retrieved_at"])
    return value, parse_popular(value["text"])


def popular_cache(path: Path, today: datetime) -> tuple[dict, dict]:
    prior = cache_entry(path) if path.exists() else None
    if prior and (today.day < 6 or prior[0]["retrieved_at"][:7] == today.strftime("%Y-%m")):
        return prior
    try:
        response = progress_meta_section()
        page = response["parse"]
        if (
            any(key in response for key in ("error", "warnings"))
            or page["title"] != PROGRESS_META_PAGE
            or type(page["revid"]) is not int
            or page["revid"] <= 0
        ):
            raise GuardError("Unexpected Meta API response.")
        text = page["wikitext"]
        parsed = parse_popular(text)
        value = {
            "revision_id": page["revid"],
            "retrieved_at": now(),
            "text": text,
            "sha256": digest(text.encode()),
        }
    except Exception:
        if prior:
            print("Meta refresh failed; retaining previous comparison snapshot.", flush=True)
            return prior
        raise
    write_json(path, value)
    return value, parsed


def wiki_url(language: str, title: str) -> str:
    return f"https://{language}.wikipedia.org/wiki/{quote(title.replace(' ', '_'), safe='')}"


def cell_text(text: str) -> str:
    """Keep external input out of wikitext control syntax."""
    return "".join(c if c.isalnum() or c in " -–.,()ôé" else f"&#{ord(c)};" for c in text)


def formatnum(value: int | str) -> str:
    """Let MediaWiki localize an ungrouped number."""
    return f"{{{{formatnum:{value}}}}}"


def numeric_cell(value: int | str) -> str:
    """Sort by the raw number, independent of the displayed separators."""
    return f'data-sort-value="{value}" | {formatnum(value)}'


def table(headers: tuple[str, ...], rows: list[tuple]) -> str:
    lines = ['{| class="wikitable sortable"', "! " + " !! ".join(headers)]
    for row in rows:
        lines += ["|-", *(f"| {value}" for value in row)]
    return "\n".join([*lines, "|}"])


def render_report(report: dict, articles: list, cache: dict, popular: dict) -> str:
    """Render exact score classes and size metrics, never infer article quality."""
    if len(articles) != report["sample_count"] or len({r["item"] for r in articles}) != 1000:
        raise GuardError("Incomplete or duplicate sample rows.")
    counts = report["counts"]
    for key in ("absent", *(category for category, _, _ in SECTIONS)):
        if sum(r["category"] == key and not r["english_excluded"] for r in articles) != counts[key]:
            raise GuardError("Sample rows do not reconcile with report counts.")
    stamp = datetime.fromisoformat(report["retrieval_finished_at"]).astimezone(UTC)
    fetched = datetime.fromisoformat(cache["retrieved_at"]).astimezone(UTC)
    mean, median = report["mean_article_size"], report["median_article_size"]
    summary = [
        ("Isa (amin'ny 100)", f"{report['score']:.2f}"),
        ("Lahatsoratra tsy misy", int(counts["absent"])),
        ("Lahatsoratra vangovango (1–9 999)", int(counts["stubs"])),
        ("Lahatsoratra (10 000–29 999)", int(counts["articles"])),
        ("Lahatsoratra lava (30 000 no ho miakatra)", int(counts["longarticles"])),
        ("Tsy tafiditra noho ny sivana teny anglisy", int(report["english_excluded"])),
        ("Habe salanisa (tarehintsoratra)", None if mean is None else f"{mean:.0f}"),
        ("Habe mediana (tarehintsoratra)", None if median is None else f"{median:.1f}"),
        ("Laharana tombanana", int(report["rank_against_reference"])),
    ]
    reference = datetime.fromisoformat(report["reference_date"]).date()
    parts = [
        MANAGED,
        "== Ambangovangony ==",
        "Vokatry ny fandrefesana ny lahatsoratra fototra 1 000 "
        f"tamin'ny {stamp:%Y-%m-%d %H:%M} UTC.",
        table(
            ("Mari-pandrefesana", 'data-sort-type="number" | Vokatra'),
            [
                (label, numeric_cell(value) if value is not None else "—")
                for label, value in summary
            ],
        ),
        "Refesina amin'ny isan'ny tarehintsoratra ny habe, fa tsy ny kalitaon'ny lahatsoratra.",
        f"Ny laharana tombanana dia mifototra amin'ny isa tamin'ny {reference:%Y-%m-%d} "
        "ho an'ireo Wikipedias hafa.",
        "Loharanon'ny fampitahana: [https://meta.wikimedia.org/w/index.php?oldid="
        f"{int(cache['revision_id'])}#Popular_Articles Popular Articles], "
        f"nalaina {fetched:%Y-%m-%d} UTC.",
    ]
    for category, heading, threshold in SECTIONS:
        selected = (r for r in articles if r["category"] == category and not r["english_excluded"])
        rows = []
        for r in sorted(selected, key=lambda x: (popular.get(x["item"], (1001,))[0], x["item"])):
            rank, peers = popular.get(r["item"], (None, []))
            title = r["resolved_title"] or r["title"]
            size = int(r["weighted_chars"])
            row = (
                f"[{wiki_url('mg', title)} {cell_text(title)}]",
                numeric_cell(rank) if rank is not None else "—",
                numeric_cell(size),
                " · ".join(
                    f"[{wiki_url(lang, name)} {lang}: {formatnum(n)}]" for lang, name, n in peers
                )
                or "—",
            )
            rows.append((*row, numeric_cell(threshold - size)) if threshold else row)
        heads = (
            "Lahatsoratra",
            'data-sort-type="number" | Laharana ao amin\'ny Meta',
            'data-sort-type="number" | Habe amin\'ny teny malagasy',
            "Haben'ny lahatsoratra efatra lehibe indrindra araka ny Meta",
        )
        if threshold:
            heads += (
                f'data-sort-type="number" | Tarehintsoratra tsy ampy hahatratra '
                f"{formatnum(threshold)}",
            )
        parts += [f"== {heading} ==", table(heads, rows)]
    return unicodedata.normalize("NFC", "\n\n".join(parts))


def publish_report(wiki: Wiki, text: str, day: Path, state_path: Path) -> dict:
    """Only this generated report, with exact base guard and persistent save receipt."""
    candidate_hash = digest(text.encode())
    if not text.startswith(MANAGED + "\n") or lint_wikitext(text):
        raise GuardError("Generated report failed wikitext validation.")
    prior = read_json(state_path) if state_path.exists() else None
    if prior and prior["status"] != "confirmed":
        raise GuardError("Prior report save unconfirmed; reconcile it before any further save.")
    base = wiki.snapshot("mg", DESTINATION, sandbox=True)
    if (
        base["title"] != DESTINATION
        or (prior is None and base["revision_id"] is not None)
        or (
            prior
            and (base["revision_id"] != prior["revision_id"] or base["sha256"] != prior["sha256"])
        )
    ):
        raise GuardError("Report page is not owned by this run history or changed since last save.")
    if base["revision_id"] is not None and base["sha256"] == candidate_hash:
        return {"status": "unchanged", "revision_id": base["revision_id"]}
    html = wiki.render(DESTINATION, text)
    (day / "preview.html").write_bytes(html.encode())
    receipt = {
        "destination": DESTINATION,
        "status": "unconfirmed",
        "attempted_at": now(),
        "base_revision_id": base["revision_id"],
        "sha256": candidate_hash,
        "preview_sha256": digest(html.encode()),
    }
    with (day / "publication.json").open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream)
    write_json(state_path, receipt)
    wiki.save(DESTINATION, text, base, "Fanavaozana ny tatitra momba ireo lahatsoratra fototra")
    actual = wiki.snapshot("mg", DESTINATION, sandbox=True)
    if (
        actual["title"] != DESTINATION
        or not actual["revision_id"]
        or actual["sha256"] != candidate_hash
    ):
        raise GuardError("Report save unconfirmed: revision or read-back differs.")
    receipt.update(status="confirmed", revision_id=actual["revision_id"], verified_at=now())
    write_json(day / "publication.json", receipt)
    write_json(state_path, receipt)
    return receipt


def reconcile_report(wiki: Wiki, state_path: Path) -> dict:
    """Confirm a timed-out report by read-back only; preserve the original receipt."""
    state = read_json(state_path)
    if state.get("destination") != DESTINATION:
        raise GuardError("Publication state does not identify the fixed report page.")
    if state.get("status") == "confirmed":
        return {"status": "already_confirmed", "revision_id": state["revision_id"]}
    if state.get("status") != "unconfirmed":
        raise GuardError("Unexpected report publication state.")

    root = state_path.parent
    receipts = [*root.glob("*/publication.json"), *root.glob("*/correction-*/publication.json")]
    matches = [
        path
        for path in receipts
        if path.resolve().is_relative_to(root.resolve()) and read_json(path) == state
    ]
    if len(matches) != 1:
        raise GuardError("Expected exactly one original receipt matching the unresolved state.")
    receipt = matches[0]
    for name, key in (("report.wiki", "sha256"), ("preview.html", "preview_sha256")):
        artifact = receipt.parent / name
        if not artifact.is_file() or digest(artifact.read_bytes()) != state[key]:
            raise GuardError(f"Unconfirmed report evidence missing or changed: {artifact}")

    live = wiki.snapshot("mg", DESTINATION, sandbox=True)
    revision = live["revision_id"]
    if (
        live["title"] != DESTINATION
        or not revision
        or revision == state["base_revision_id"]
        or live["sha256"] != state["sha256"]
    ):
        raise GuardError(
            f"Save remains unconfirmed (live revision {revision}); no edit was sent. "
            "Retain the receipt; do not retry the write."
        )
    confirmed = {
        **state,
        "status": "confirmed",
        "revision_id": revision,
        "verified_at": now(),
        "reconciled_from": receipt.relative_to(root).as_posix(),
    }
    write_json(state_path, confirmed)
    return confirmed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--publish", action="store_true", help="Update the fixed bot subpage")
    mode.add_argument("--reconcile", action="store_true", help="Verify an uncertain save, no edit")
    parser.add_argument(
        "--republish", action="store_true", help="Publish a correction from today's completed run"
    )
    parser.add_argument("--scheduled", action="store_true", help="Run only during 21:00 UTC hour")
    parser.add_argument("--cached-score", type=Path, help="Use an existing score directory locally")
    args = parser.parse_args(argv)
    today = datetime.now(UTC)
    if args.reconcile and (args.scheduled or args.cached_score):
        parser.error("--reconcile is a standalone manual check.")
    if args.scheduled and today.hour != 21:
        return 0
    if args.publish and args.cached_score:
        parser.error("--cached-score is only for local preview.")
    if args.republish and (not args.publish or args.scheduled):
        parser.error("--republish requires --publish and is for manual runs only.")
    if os.getenv("MGWIKI_BROKER_SOCKET") or os.getenv("MGWIKI_CAPABILITY_FILE"):
        parser.error("Report workflow is unsupported by configured broker; no fallback.")
    os.environ.setdefault("PYWIKIBOT_DIR", str(Path.home() / ".pywikibot"))
    DIRECTORY.mkdir(parents=True, exist_ok=True)
    try:
        with (DIRECTORY / "run.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            state = DIRECTORY / "publication-state.json"
            if args.reconcile:
                if not state.is_file():
                    raise GuardError("No publication-state.json; nothing to reconcile.")
                print(json.dumps(reconcile_report(Wiki(), state), ensure_ascii=True))
                return 0
            day = DIRECTORY / today.date().isoformat()
            day.mkdir(exist_ok=True)
            publication_blocked = (
                args.publish and state.exists() and read_json(state)["status"] != "confirmed"
            )
            score = args.cached_score or day / "score"
            if args.republish:
                first_receipt = day / "publication.json"
                current = read_json(state) if state.is_file() else {}
                if (
                    not (score / "articles.csv").is_file()
                    or not first_receipt.is_file()
                    or not (
                        read_json(first_receipt)["status"] == "confirmed"
                        or current.get("reconciled_from")
                        == first_receipt.relative_to(DIRECTORY).as_posix()
                    )
                    or current.get("status") != "confirmed"
                ):
                    raise GuardError(
                        "Republish requires today's completed score and confirmed report."
                    )
            if not args.cached_score and not (score / "articles.csv").is_file():
                flags = ["--resume"] if score.exists() else []
                score_main(["--sample", str(DEFAULT_SAMPLE), "--output", str(score), *flags])
            report_path = score / "report-with-sizes.json"
            report = read_json(report_path if report_path.exists() else score / "report.json")
            articles = read_json(score / "articles.json")
            cache_path = DIRECTORY / "popular.json"
            cache, popular = popular_cache(cache_path, today)
            text = render_report(report, articles, cache, popular)
            attempt = day
            if publication_blocked:
                attempt = Path(tempfile.mkdtemp(prefix="publication-blocked-", dir=day))
            elif args.republish:
                attempt = Path(tempfile.mkdtemp(prefix="correction-", dir=day))
            candidate = attempt / ("report.wiki" if args.publish else "preview-report.wiki")
            if candidate.exists() and args.publish:
                if candidate.read_bytes() != text.encode():
                    raise GuardError("Today's publication candidate changed; inspect it first.")
            else:
                candidate.write_bytes(text.encode())
            if publication_blocked:
                raise GuardError(
                    f"Local report saved to {candidate}. Publication skipped: prior save "
                    "unconfirmed; reconcile it before any further wiki edit."
                )
            if args.publish:
                if datetime.fromisoformat(report["retrieval_finished_at"]).date() != today.date():
                    raise GuardError("Score snapshot is not from today; refusing publication.")
                print(json.dumps(publish_report(Wiki(), text, attempt, state), ensure_ascii=True))
            else:
                print(candidate)
    except Exception as exc:
        parser.exit(1, f"Report stopped: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
