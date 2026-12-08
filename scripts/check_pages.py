#!/usr/bin/env python3
"""Read-only existence check for local pages/templates; one guarded API request."""

import json
import sys

from mgwiki_editor.core import Wiki


def main(titles: list[str]) -> int:
    wiki = Wiki()
    data = (
        wiki.site("mg")
        .simple_request(
            action="query",
            titles="|".join(titles),
            prop="info",
            formatversion=2,
        )
        .submit()
    )
    for page in data.get("query", {}).get("pages", []):
        print(
            json.dumps(
                {
                    "title": page.get("title"),
                    "ns": page.get("ns"),
                    "missing": page.get("missing", False),
                    "invalid": page.get("invalid", False),
                    "lastrevid": page.get("lastrevid"),
                    "length": page.get("length"),
                },
                ensure_ascii=False,
            )
        )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
