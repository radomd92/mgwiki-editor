"""Read-only guarded Wikipedia name evidence for exact Q321 identities."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mgwiki_editor.core import Wiki

job = Path("runs/backlog-q321-milky-way-20261212-a1/evidence/link-batches")
wiki = Wiki()
# No redirect following. Exact source Chinese titles searched for English interlanguage.
titles = ["天鹅-矩尺臂", "盾牌-半人马臂", "船底-人马臂", "猎户-天鹅臂", "天鹤座", "费米伽马射线空间望远镜", "天鹅臂", "织女星"]
out = job / "structure-canonical-names-en.json"
if not out.exists():
    response = wiki.site("zh").simple_request(action="query", titles="|".join(titles), prop="langlinks|revisions", lllang="en", lllimit="max", rvprop="ids|content", rvslots="main", formatversion=2).submit()
    out.write_text(json.dumps({"requested_titles": titles, "response": response}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("pinned", out, "page count", len(response.get("query", {}).get("pages", [])), flush=True)
    if any(key in response for key in ("continue", "error", "errors", "warnings")):
        raise RuntimeError("Incomplete name response; inspect exact raw evidence")
else:
    print("reusing", out)
# A person identity search is not a verified match; save candidates only.
for lang, query, filename in [("en", '"Martin Weinberg" Amherst Milky Way', "martin-identity-search-en.json"), ("mg", '"ivon’ny Vahindanitra"', "galactic-center-search-mg.json"), ("mg", '"vondron-kintana miolikolika"', "spiral-galaxy-search-mg.json")]:
    destination = job / filename
    if destination.exists():
        continue
    response = wiki.site(lang).simple_request(action="query", list="search", srsearch=query, srnamespace=0, srlimit=8, formatversion=2).submit()
    destination.write_text(json.dumps({"language": lang, "query": query, "response": response}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("pinned", destination, "search results", len(response.get("query", {}).get("search", [])), flush=True)
    if any(key in response for key in ("continue", "error", "errors", "warnings")):
        raise RuntimeError("Incomplete search response; inspect exact raw evidence")
