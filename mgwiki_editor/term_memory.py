"""Offline index of historical draft choices. No promotion or dictionary verification."""

import argparse
import json
import sqlite3
import sys
import unicodedata
from collections import Counter
from contextlib import closing
from pathlib import Path

import mwparserfromhell

from .artifacts import write_new
from .core import GuardError, digest
from .terminology import prose_parts

DATABASE = Path("runs/term-memory.sqlite")
FIELDS = ("source_language", "source_term", "chosen_expression", "domain", "source_sense")


def key(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().replace("’", "'").split())


def occurs(text, phrase):
    start = text.find(phrase)
    while start >= 0:
        end = start + len(phrase)
        if not (start and (text[start - 1].isalnum() or text[start - 1] == "_")) and not (
            end < len(text) and (text[end].isalnum() or text[end] == "_")
        ):
            return True
        start = text.find(phrase, start + 1)
    return False


def build(root, output):
    stats = Counter()
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
            CREATE TABLE jobs(id INTEGER PRIMARY KEY, name TEXT, memo_sha TEXT, draft_sha TEXT);
            CREATE TABLE choices(lang TEXT, term TEXT, mg TEXT, domain TEXT, sense TEXT,
                status TEXT, job INTEGER, position INTEGER, lookup TEXT, topic TEXT);
        """)
        for memo in sorted(root.glob("*/vocabulary.json")):
            job = memo.parent
            draft = job / "draft.wiki"
            if job.is_symlink() or memo.is_symlink() or draft.is_symlink() or not draft.is_file():
                stats["skipped_jobs"] += 1
                continue
            raw, article = memo.read_bytes(), draft.read_bytes()
            records = json.loads(raw)
            if not isinstance(records, list):
                raise GuardError(f"Expected vocabulary array: {memo}")
            code = mwparserfromhell.parse(article.decode("utf-8"))
            prose = "\n".join(key(t) for _, t in prose_parts(code, bare_links=True))
            job_id = db.execute(
                "INSERT INTO jobs VALUES(NULL,?,?,?)", (job.name, digest(raw), digest(article))
            ).lastrowid
            stats["jobs"] += 1
            for index, row in enumerate(records):
                stats["records"] += 1
                if not isinstance(row, dict) or row.get("status") not in (
                    "descriptive",
                    "verified",
                ):
                    stats["excluded"] += 1
                    continue
                if not all(isinstance(row.get(k), str) and row[k].strip() for k in FIELDS):
                    stats["incomplete"] += 1
                    continue
                lang, term, mg, domain, sense = (row[k].strip() for k in FIELDS)
                if key(term) == key(mg) or not any(c.isalpha() for c in term):
                    stats["unchanged_or_symbol"] += 1
                    continue
                if not occurs(prose, key(mg)):
                    stats["no_prose_match"] += 1
                    continue
                db.execute(
                    "INSERT INTO choices VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (
                        lang,
                        term,
                        mg,
                        domain,
                        sense,
                        row["status"],
                        job_id,
                        index,
                        key(term),
                        key(domain),
                    ),
                )
                stats["indexed"] += 1
        if not stats["indexed"]:
            raise GuardError("No matching vocabulary records.")
        db.execute("CREATE INDEX terms ON choices(lookup)")
        db.commit()
        write_new({output: db.serialize()})
    return dict(stats)


def lookup(database, terms, language=None, domain=None, limit=8, offset=0):
    filters, args = [], []
    if terms:
        filters.append("lookup IN (" + ",".join("?" for _ in terms) + ")")
        args.extend(map(key, terms))
    if language:
        filters.append("lang = ? COLLATE NOCASE")
        args.append(language)
    if domain:
        filters.append("instr(topic, ?) > 0")
        args.append(key(domain))
    sql = (
        """
        SELECT lang,term,mg,domain,sense,status,min(rowid),count(distinct job)
        FROM choices WHERE """
        + " AND ".join(filters)
        + """
        GROUP BY lang,term,mg,domain,sense,status
        ORDER BY 8 DESC, 1,2,3,4,5,6 LIMIT ? OFFSET ?
    """
    )
    with closing(sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        return db.execute(sql, [*args, limit + 1, offset]).fetchall()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DATABASE)
    parser.add_argument("--build", type=Path, metavar="RUNS")
    parser.add_argument("--language")
    parser.add_argument("--domain")
    parser.add_argument("--limit", type=int, default=8)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--ref", type=int, help="Resolve result ID to job and zero-based memo row")
    parser.add_argument("terms", nargs="*")
    args = parser.parse_args(argv)
    if sum((bool(args.build), args.ref is not None, bool(args.terms or args.domain))) != 1:
        parser.error("Choose --build RUNS, --ref ID, or source terms and/or --domain.")
    if not 1 <= args.limit <= 30 or args.offset < 0:
        parser.error("Use --limit 1..30 and nonnegative --offset.")
    try:
        if args.build:
            print(json.dumps(build(args.build, args.db)))
        elif args.ref is not None:
            with closing(sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)) as db:
                db.row_factory = sqlite3.Row
                row = db.execute(
                    """
                    SELECT name,position,memo_sha,draft_sha FROM choices c JOIN jobs j ON c.job=j.id
                    WHERE c.rowid=?
                """,
                    (args.ref,),
                ).fetchone()
                if row is None:
                    raise GuardError("Unknown reference.")
                print(json.dumps(dict(row), ensure_ascii=False))
        else:
            rows = lookup(args.db, args.terms, args.language, args.domain, args.limit, args.offset)
            print("lang|term|mg|domain|sense|job status|ref|jobs")
            for row in rows[: args.limit]:
                print(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
            if len(rows) > args.limit:
                print(f"more: --offset {args.offset + args.limit}")
    except (OSError, ValueError, sqlite3.Error, GuardError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
