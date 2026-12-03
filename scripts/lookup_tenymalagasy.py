#!/usr/bin/env python3
"""Read-only, sense-review-required lookup of the local Tenymalagasy index."""

import argparse
import hashlib
import json
import re
import sqlite3
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parents[1] / "tenymalagasy.sqlite"
COLUMNS = {"en": "english", "fr": "french", "mg": "word"}


def lookup(path, term, language, limit=20):
    """Return exact word/gloss occurrences, never an approved translation."""
    if not path.is_file():
        raise FileNotFoundError(f"Missing local index: {path}")
    column = COLUMNS[language]
    needle = term.strip()
    if not needle or limit < 1:
        raise ValueError("term must be nonempty and limit positive")
    # LIKE only narrows candidates; word boundaries prevent field/ricefield matches.
    escaped = needle.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = re.compile(r"(?<!\w)" + re.escape(needle) + r"(?!\w)", re.IGNORECASE)
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    rows = []
    count = 0
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.execute("PRAGMA query_only=ON")
        query = f"""SELECT e.page_url, e.position, e.word, e.word_url,
                            e.malagasy_cell, e.english, e.french, p.fetched_at
                     FROM entries AS e JOIN pages AS p ON p.url = e.page_url
                     WHERE {column} LIKE ? ESCAPE '\\'
                     ORDER BY e.page_url, e.position"""
        for row in db.execute(query, (f"%{escaped}%",)):
            text = row[{"mg": 2, "en": 5, "fr": 6}[language]]
            if not pattern.search(text):
                continue
            count += 1
            if len(rows) < limit:
                rows.append(dict(zip(
                    ("page_url", "position", "word", "word_url", "malagasy_cell",
                     "english", "french", "fetched_at"), row, strict=True,
                )))
    return {
        "source": "tenymalagasy.org/bins/alphaLists index (local archive)",
        "database": str(path.resolve()), "database_sha256": digest.hexdigest(),
        "query": {"term": term, "language": language, "match": "whole term in index gloss/word"},
        "total_matches": count, "truncated": count > limit,
        "status": "source_attested_candidates_not_verified_senses", "rows": rows,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--term", required=True)
    parser.add_argument("--language", choices=COLUMNS, required=True)
    parser.add_argument("--database", type=Path, default=DEFAULT_DB)
    parser.add_argument("--limit", type=int, default=20)
    parser.add_argument("--output", type=Path, help="new job-local JSON evidence file")
    args = parser.parse_args(argv)
    try:
        result = lookup(args.database, args.term, args.language, args.limit)
        data = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
        if args.output:
            with args.output.open("x", encoding="utf-8") as target:
                target.write(data)
        else:
            print(data, end="")
    except (OSError, sqlite3.Error, ValueError) as exc:
        parser.exit(1, f"lookup failed: {exc}\n")


if __name__ == "__main__":
    main()
