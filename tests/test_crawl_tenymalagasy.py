"""Offline crawler tests; never contact tenymalagasy.org."""

import importlib.util
import sqlite3
from pathlib import Path
from urllib.robotparser import RobotFileParser

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "crawl_tenymalagasy.py"
spec = importlib.util.spec_from_file_location("crawl_tenymalagasy", SCRIPT)
crawler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(crawler)

MENU = """
<table class='menuLink'>
<tr title='teny 2' class='inactiveMenuLink'><td>a</td><td>-</td><td>abe</td></tr>
<tr title='teny 3'><td><a href='/bins/alphaLists?lang=mg&amp;range=w-z'>za</a></td></tr>
<tr title='teny 2'><td><a href='/bins/alphaLists?lang=mg&amp;range=b-c'>ba</a></td></tr>
</table>
"""
LANDING = (
    MENU
    + """
<table class='menuLink'>
<tr><td>Malagasy</td><td><a href='/bins/alphaLists?lang=en'>English</a></td></tr>
<tr valign='top' class='menuLink'><td><a href='/bins/teny2/aba'><u>a</u>ba</a>
(<a href='/bins/teny2/baby'>baby</a>)</td>
<td><a href='/bins/teny2/father'>father (a)</a></td>
<td><a href='/bins/teny2/pere'>père (un)</a>, <a href='/bins/teny2/papa'>papa</a></td></tr>
<tr valign='top' class='menuLink'><td><a href='/bins/teny2/aba'>Aba</a></td>
<td></td><td></td></tr>
</table>
"""
)
RANGE = (
    MENU
    + """
<table class='menuLink'>
<tr valign='top' class='menuLink'><td><a href='/bins/teny2/za'>za</a></td>
<td></td><td><a href='/bins/teny2/baobab'>baobab</a></td></tr>
</table>
"""
)


def test_index_parser_preserves_rows_and_excludes_navigation():
    ranges, rows = crawler.parse_index(LANDING)
    assert ranges == [
        crawler.INDEX + "?lang=mg&range=w-z",
        crawler.INDEX + "?lang=mg&range=b-c",
    ]
    assert rows == [
        ("aba", crawler.BASE + "/bins/teny2/aba", "aba (baby)", "father (a)", "père (un), papa"),
        ("Aba", crawler.BASE + "/bins/teny2/aba", "Aba", "", ""),
    ]


def test_invalid_layout_and_external_links_rejected():
    with pytest.raises(ValueError, match="layout changed"):
        crawler.parse_index("<html>error</html>")
    assert crawler.allowed_url("https://other.example/bins/teny2/a", "/bins/teny2/") is None
    assert crawler.allowed_url("/bins/teny2-external/a", "/bins/teny2/") is None


def test_index_parser_handles_site_rows_with_unclosed_final_cell():
    html = (
        MENU
        + """
    <tr valign='top' class='menuLink'><td><a href='/bins/teny2/a'>a</a></td>
    <td></td><td></tr>
    <tr valign='top' class='menuLink'><td><a href='/bins/teny2/aba'>aba</a></td>
    <td></td><td><a href='/bins/teny2/pere'>père</a></tr>
    """
    )
    _, rows = crawler.parse_index(html)
    assert [row[0] for row in rows] == ["a", "aba"]
    assert rows[-1][-1] == "père"


class FakeFetcher:
    def __init__(self, fail_on=None):
        self.fail_on = fail_on
        self.calls = []
        self.robots = RobotFileParser()
        self.robots.parse(["User-agent: *", "Disallow: /restricted/"])

    def load_robots(self):
        self.calls.append("robots")

    def fetch(self, url):
        self.calls.append(url)
        if url == self.fail_on:
            raise RuntimeError("network failure")
        if url == crawler.INDEX:
            return LANDING
        if url.startswith(crawler.INDEX + "?"):
            return RANGE
        if url.endswith("/bins/teny2/aba") or url.endswith("/bins/teny2/za"):
            return "<span class='entryWord'>word</span>"
        raise AssertionError(f"unexpected URL: {url}")


def test_crawl_resumes_without_duplicate_rows_or_details(tmp_path):
    path = tmp_path / "dictionary.sqlite"
    first = crawler.INDEX + "?lang=mg&range=w-z"
    with sqlite3.connect(path) as db:
        crawler.init_db(db)
        with pytest.raises(RuntimeError, match="network failure"):
            crawler.crawl(db, FakeFetcher(fail_on=first))
        assert db.execute("SELECT count(*) FROM pages").fetchone()[0] == 1
        crawler.crawl(db, FakeFetcher(), details=True)
        assert db.execute("SELECT count(*) FROM pages").fetchone()[0] == 3
        assert db.execute("SELECT count(*) FROM entries").fetchone()[0] == 4
        assert db.execute("SELECT count(*) FROM detail_pages").fetchone()[0] == 2
        crawler.crawl(db, FakeFetcher(), details=True)
        assert db.execute("SELECT count(*) FROM entries").fetchone()[0] == 4


def test_robots_parser_blocks_disallowed_paths():
    robots = RobotFileParser()
    robots.parse(["User-agent: *", "Disallow: /bins/alphaLists"])
    fetcher = crawler.Fetcher(2, 10)
    fetcher.robots = robots
    with pytest.raises(RuntimeError, match="Blocked by robots"):
        fetcher.fetch(crawler.INDEX)
