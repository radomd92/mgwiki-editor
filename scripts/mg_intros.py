"""Read-only batch helper: existence + intro extract for Malagasy page titles.

Usage:
  python3 scripts/mg_intros.py --titles titles.json --output out.json

Uses mgwiki_editor.core.Wiki (shared transport/pacing). One API request per 50
titles. No writes, no external hosts.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from mgwiki_editor.core import Wiki


def chunks(values: list[str], size: int) -> list[list[str]]:
    return [values[i : i + size] for i in range(0, len(values), size)]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--titles", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--lang", default="mg")
    args = parser.parse_args()

    titles = json.loads(Path(args.titles).read_text(encoding="utf-8"))
    wiki = Wiki()
    site = wiki.site(args.lang)
    import pywikibot

    pages: dict[str, dict] = {}
    for batch in chunks(titles, 50):
        request = pywikibot.data.api.Request(
            site=site,
            parameters={
                "action": "query",
                "prop": "extracts|info",
                "exintro": 1,
                "explaintext": 1,
                "exchars": 400,
                "titles": "|".join(batch),
                "redirects": 1,
                "format": "json",
                "formatversion": 2,
            },
        )
        data = request.submit()
        query = data.get("query", {})
        redirects = {item["from"]: item["to"] for item in query.get("redirects", [])}
        for page in query.get("pages", []):
            pages[page["title"]] = {
                "missing": bool(page.get("missing")),
                "redirect_from": [k for k, v in redirects.items() if v == page["title"]],
                "intro": page.get("extract", ""),
            }

    Path(args.output).write_text(
        json.dumps(pages, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    existing = sum(1 for value in pages.values() if not value["missing"])
    print(f"titles={len(titles)} existing={existing} output={args.output}")


if __name__ == "__main__":
    main()
