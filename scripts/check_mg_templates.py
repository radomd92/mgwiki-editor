"""Read-only existence check for mgwiki pages (templates/modules).

Uses the shared guarded Wiki transport. No writes, no redirects followed
beyond MediaWiki's normal resolved-title reporting.
"""

from __future__ import annotations

import json
import sys

from mgwiki_editor.core import Wiki


def main(titles: list[str]) -> int:
    wiki = Wiki()
    site = wiki.site("mg")
    out = []
    for i in range(0, len(titles), 50):
        batch = titles[i : i + 50]
        data = site.simple_request(
            action="query",
            titles="|".join(batch),
            prop="info",
            redirects=1,
            formatversion=2,
        ).submit()
        query = data.get("query", {})
        redirects = {
            r.get("from"): r.get("to") for r in query.get("redirects", []) if isinstance(r, dict)
        }
        pages = query.get("pages", [])
        for page in pages:
            out.append(
                {
                    "requested": page.get("title"),
                    "resolved": redirects.get(page.get("title"), page.get("title")),
                    "missing": bool(page.get("missing")),
                    "pageid": page.get("pageid"),
                    "ns": page.get("ns"),
                }
            )
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
