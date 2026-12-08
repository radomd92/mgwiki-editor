"""Read local template wikitext via guarded API; read-only evidence."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mgwiki_editor.core import Wiki

TITLES = ["Endrika:Cite web", "Endrika:Convert", "Endrika:As of", "Endrika:Lang", "Endrika:Infobox pays"]


def main() -> int:
    wiki = Wiki()
    site = wiki.site("mg")
    data = site.simple_request(
        action="query",
        titles="|".join(TITLES),
        prop="revisions",
        rvprop="content",
        rvslots="main",
        formatversion=2,
    ).submit()
    out = {}
    for page in data.get("query", {}).get("pages", []):
        rev = (page.get("revisions") or [{}])[0]
        out[page["title"]] = rev.get("slots", {}).get("main", {}).get("content", "")
    target = Path("/tmp/opencode/japan-templates-src.json")
    target.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(str(target), {k: len(v) for k, v in out.items()})
    return 0


if __name__ == "__main__":
    sys.exit(main())
