"""Read-only batch helper: map French titles to Malagasy langlinks and check mg page existence.

Usage:
  python3 scripts/check_langlinks.py --titles titles.json --output out.json

This uses mgwiki_editor.core.Wiki so the shared transport guard applies. One API
request per 50 titles; no external hosts, no writes.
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
    parser.add_argument("--lang", default="fr")
    parser.add_argument("--target-lang", default="mg")
    args = parser.parse_args()

    titles = json.loads(Path(args.titles).read_text(encoding="utf-8"))
    wiki = Wiki()
    site = wiki.site(args.lang)
    import pywikibot

    mapping: dict[str, str | None] = {}
    normalized: dict[str, str] = {}
    for batch in chunks(titles, 50):
        request = pywikibot.data.api.Request(
            site=site,
            parameters={
                "action": "query",
                "prop": "langlinks",
                "lllang": args.target_lang,
                "titles": "|".join(batch),
                "redirects": 1,
                "format": "json",
                "formatversion": 2,
            },
        )
        data = request.submit()
        query = data.get("query", {})
        for item in query.get("normalized", []):
            normalized[item["from"]] = item["to"]
        for item in query.get("redirects", []):
            normalized[item["from"]] = item["to"]
        found = {page["title"]: page for page in query.get("pages", [])}
        for title in batch:
            resolved = normalized.get(title, title)
            page = found.get(resolved, {})
            links = page.get("langlinks") or []
            mapping[title] = links[0]["title"] if links else None

    existence: dict[str, bool] = {}
    mg_titles = sorted({value for value in mapping.values() if value})
    mg_site = wiki.site("mg")
    for batch in chunks(mg_titles, 50):
        request = pywikibot.data.api.Request(
            site=mg_site,
            parameters={
                "action": "query",
                "titles": "|".join(batch),
                "redirects": 1,
                "format": "json",
                "formatversion": 2,
            },
        )
        data = request.submit()
        for page in data.get("query", {}).get("pages", []):
            existence[page["title"]] = not page.get("missing")

    payload = {"source_lang": args.lang, "mapping": mapping, "mg_exists": existence}
    Path(args.output).write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    linked = sum(1 for value in mapping.values() if value)
    print(f"titles={len(titles)} linked={linked} output={args.output}")


if __name__ == "__main__":
    main()
