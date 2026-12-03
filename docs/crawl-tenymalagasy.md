# Archive the Tenymalagasy alphabetical index

```bash
python3 scripts/crawl_tenymalagasy.py /path/to/tenymalagasy.sqlite
```

The script discovers every Malagasy `alphaLists` range from the site's own menu,
including ranges covering A–Z. It saves each index page's full HTML in `pages`
and each displayed row (word, link, complete Malagasy cell, English and French
glosses) in `entries`. Rows retain their page and position, including duplicate
words. An interruption leaves completed pages intact; rerun the same command
to resume. The landing page and `robots.txt` are checked again on every run.

To also save the full HTML of distinct linked `/bins/teny2/` entry pages:

```bash
python3 scripts/crawl_tenymalagasy.py /path/to/tenymalagasy.sqlite --details
```

Detail HTML goes into `detail_pages`; it is not parsed into separate definitions.
This option makes potentially tens of thousands of requests and may take days.
Use `--max-ranges 2` for a small trial (includes the landing page), or `--delay 5`
to slow down; minimum delay is one second. On robots denial or unrecoverable HTTP
error, the script stops without marking that page complete. It accesses no other
site sections or translated-language domains.

Example query:

```bash
sqlite3 /path/to/tenymalagasy.sqlite \
  'SELECT word, english, french FROM entries WHERE word = "aba";'
```

The site's content belongs to its respective rightsholders. Check its reuse
terms before redistributing the database or importing entries into another work.
