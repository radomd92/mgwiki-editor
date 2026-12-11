#!/usr/bin/env python3
"""Read-only existence check for Malagasy Wikipedia page titles (one batched query per 50)."""
from __future__ import annotations

import argparse
import json
import sys

from mgwiki_editor.core import Wiki


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lang", default="mg")
    parser.add_argument("titles", nargs="+")
    args = parser.parse_args()
    wiki = Wiki()
    site = wiki.site(args.lang)
    out = {}
    for i in range(0, len(args.titles), 50):
        chunk = args.titles[i : i + 50]
        data = site.simple_request(
            action="query",
            titles="|".join(chunk),
            prop="info",
            redirects=0,
            formatversion=2,
        ).submit()
        pages = data.get("query", {}).get("pages", [])
        for page in pages:
            out[page.get("title", "")] = {
                "exists": not page.get("missing", False),
                "invalid": page.get("invalid", False),
                "redirect": page.get("redirect", False),
            }
    json.dump(out, sys.stdout, ensure_ascii=False, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
