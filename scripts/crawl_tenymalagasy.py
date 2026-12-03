#!/usr/bin/env python3
"""Archive tenymalagasy.org's Malagasy alphabetical index in SQLite.

Run with --details to also archive each distinct linked Malagasy entry page.
Only the alphabet index and its own /bins/teny2/ entry links are followed.
"""

import argparse
import sqlite3
import sys
import time
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urljoin, urlsplit
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser

BASE = "https://tenymalagasy.org"
INDEX = f"{BASE}/bins/alphaLists"
ROBOTS = f"{BASE}/robots.txt"
USER_AGENT = "TenymalagasyIndexArchive/1.0 (personal research; polite crawler)"


def allowed_url(href, prefix):
    url = urljoin(BASE, href)
    parsed = urlsplit(url)
    if parsed.scheme != "https" or parsed.netloc != "tenymalagasy.org":
        return None
    if not parsed.path.startswith(prefix):
        return None
    return url


class IndexParser(HTMLParser):
    """Extract range links and three-column entry rows, excluding site navigation."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ranges = []
        self.rows = []
        self._row = None
        self._cell = None
        self._anchor = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "tr" and attrs.get("class") == "menuLink" and attrs.get("valign") == "top":
            self._row = []
            self._cell = None
        elif tag == "td" and self._row is not None:
            self._cell = {"text": [], "links": []}
        elif tag == "a":
            href = attrs.get("href", "")
            url = allowed_url(href, "/bins/alphaLists")
            if url and urlsplit(url).path == "/bins/alphaLists":
                query = parse_qs(urlsplit(url).query)
                if query.get("lang") == ["mg"] and query.get("range"):
                    if url not in self.ranges:
                        self.ranges.append(url)
            if self._cell is not None:
                self._anchor = {"href": href, "text": []}

    def handle_data(self, data):
        if self._cell is not None:
            self._cell["text"].append(data)
        if self._anchor is not None:
            self._anchor["text"].append(data)

    def handle_endtag(self, tag):
        if tag == "a":
            if self._anchor is not None and self._cell is not None:
                self._anchor["text"] = " ".join("".join(self._anchor["text"]).split())
                self._cell["links"].append(self._anchor)
            self._anchor = None
        elif tag in ("td", "tr") and self._cell is not None:
            self._cell["text"] = " ".join("".join(self._cell["text"]).split())
            if self._row is not None:
                self._row.append(self._cell)
            self._cell = None
        if tag == "tr" and self._row is not None:
            if len(self._row) == 3 and self._row[0]["links"]:
                first = self._row[0]["links"][0]
                url = allowed_url(first["href"], "/bins/teny2/")
                if url:
                    self.rows.append(
                        (first["text"], url, self._row[0]["text"],
                         self._row[1]["text"], self._row[2]["text"])
                    )
            self._row = None


def parse_index(html):
    parser = IndexParser()
    parser.feed(html)
    parser.close()
    if not parser.ranges or not parser.rows:
        raise ValueError("Index layout changed or page empty; refusing to mark page complete")
    return parser.ranges, parser.rows


class Fetcher:
    def __init__(self, delay, timeout):
        self.delay = delay
        self.timeout = timeout
        self.last_request = None
        self.robots = None

    def fetch(self, url, *, check_robots=True):
        if check_robots and (self.robots is None or not self.robots.can_fetch(USER_AGENT, url)):
            raise RuntimeError(f"Blocked by robots.txt: {url}")
        for attempt in range(3):
            if self.last_request is not None:
                time.sleep(max(0, self.delay - (time.monotonic() - self.last_request)))
            self.last_request = time.monotonic()
            try:
                req = Request(url, headers={"User-Agent": USER_AGENT})
                with urlopen(req, timeout=self.timeout) as resp:
                    if resp.geturl() != url:
                        raise RuntimeError(f"Unexpected redirect: {url} -> {resp.geturl()}")
                    return resp.read().decode("utf-8")
            except HTTPError as exc:
                if exc.code not in (429, 500, 502, 503, 504) or attempt == 2:
                    raise
                retry_after = exc.headers.get("Retry-After", "")
                if retry_after.isdecimal():
                    time.sleep(min(int(retry_after), 60))
                else:
                    time.sleep(2**attempt)
            except (URLError, TimeoutError):
                if attempt == 2:
                    raise
                time.sleep(2**attempt)
        raise AssertionError("unreachable")

    def load_robots(self):
        text = self.fetch(ROBOTS, check_robots=False)
        robots = RobotFileParser()
        robots.parse(text.splitlines())
        self.robots = robots
        if not robots.can_fetch(USER_AGENT, INDEX):
            raise RuntimeError("Index disallowed by robots.txt")


def init_db(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS pages (
            url TEXT PRIMARY KEY, html TEXT NOT NULL,
            fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS entries (
            page_url TEXT NOT NULL REFERENCES pages(url), position INTEGER NOT NULL,
            word TEXT NOT NULL, word_url TEXT NOT NULL, malagasy_cell TEXT NOT NULL,
            english TEXT NOT NULL, french TEXT NOT NULL,
            PRIMARY KEY (page_url, position)
        );
        CREATE INDEX IF NOT EXISTS entries_word ON entries(word);
        CREATE TABLE IF NOT EXISTS detail_pages (
            url TEXT PRIMARY KEY, html TEXT NOT NULL,
            fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
    """)


def crawl(db, fetcher, *, details=False, max_ranges=None):
    fetcher.load_robots()
    # Always read the landing page to discover today's complete range menu.
    landing = fetcher.fetch(INDEX)
    ranges, rows = parse_index(landing)
    targets = [INDEX, *ranges]
    for url in targets[:max_ranges]:
        if db.execute("SELECT 1 FROM pages WHERE url=?", (url,)).fetchone():
            print(f"skip {url}", file=sys.stderr)
            continue
        if url == INDEX:
            html = landing
            page_rows = rows
        else:
            html = fetcher.fetch(url)
            _, page_rows = parse_index(html)
        with db:
            db.execute("INSERT INTO pages(url, html) VALUES (?, ?)", (url, html))
            db.executemany(
                "INSERT INTO entries VALUES (?, ?, ?, ?, ?, ?, ?)",
                ((url, i, *row) for i, row in enumerate(page_rows, 1)),
            )
        print(f"saved {url}: {len(page_rows)} entries", file=sys.stderr)

    if details:
        urls = db.execute("SELECT DISTINCT word_url FROM entries ORDER BY word_url")
        for (url,) in urls:
            if db.execute("SELECT 1 FROM detail_pages WHERE url=?", (url,)).fetchone():
                continue
            if not fetcher.robots.can_fetch(USER_AGENT, url):
                print(f"robots disallowed {url}", file=sys.stderr)
                continue
            html = fetcher.fetch(url)
            if "class='entryWord'" not in html and 'class="entryWord"' not in html:
                raise ValueError(f"Unexpected detail layout: {url}")
            with db:
                db.execute("INSERT INTO detail_pages(url, html) VALUES (?, ?)", (url, html))
            print(f"saved detail {url}", file=sys.stderr)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", help="SQLite database file (existing data preserved on resume)")
    parser.add_argument(
        "--details", action="store_true", help="also save each distinct entry detail HTML"
    )
    parser.add_argument(
        "--delay", type=float, default=2.0, help="minimum seconds between requests (default: 2)"
    )
    parser.add_argument("--timeout", type=float, default=30.0, help="request timeout in seconds")
    parser.add_argument("--max-ranges", type=int, help="stop after N ranges (for testing)")
    args = parser.parse_args(argv)
    if args.delay < 1 or args.timeout <= 0 or (args.max_ranges is not None and args.max_ranges < 1):
        parser.error("--delay must be >= 1; --timeout and --max-ranges must be positive")
    try:
        with sqlite3.connect(args.output) as db:
            init_db(db)
            crawl(db, Fetcher(args.delay, args.timeout), details=args.details,
                  max_ranges=args.max_ranges)
    except (HTTPError, URLError, TimeoutError, RuntimeError, ValueError, UnicodeError) as exc:
        parser.exit(1, f"crawl stopped (rerun to resume): {exc}\n")


if __name__ == "__main__":
    main()
