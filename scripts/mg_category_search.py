from __future__ import annotations
import json, sys
from pathlib import Path
from mgwiki_editor.core import Wiki
wiki = Wiki(); site = wiki.site("mg")
out = {}
for q in sys.argv[2:]:
    data = site.simple_request(action="query", list="search", srsearch=q, srnamespace="14", srlimit="20", formatversion=2).submit()
    out[q] = [x.get("title") for x in data.get("query", {}).get("search", [])]
Path(sys.argv[1]).write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
