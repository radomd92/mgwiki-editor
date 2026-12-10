import json
import sys
from mgwiki_editor.core import Wiki

# Batch existence check for mg.wikipedia titles (max 50 per request).
wiki = Wiki()
titles = [t for t in sys.argv[1:] if t]
out = {}
for i in range(0, len(titles), 50):
    chunk = titles[i:i + 50]
    data = wiki.site("mg").simple_request(
        action="query", titles="|".join(chunk), prop="info", formatversion=2,
        redirects=1,
    ).submit()
    norm = {n["from"]: n["to"] for n in data["query"].get("normalized", [])}
    redir = {r["from"]: r["to"] for r in data["query"].get("redirects", [])}
    pages = {p["title"]: p for p in data["query"]["pages"]}
    for t in chunk:
        key = norm.get(t, t)
        key = redir.get(key, key)
        p = pages.get(key)
        if p is None:
            out[t] = "unknown"
        elif p.get("missing"):
            out[t] = "missing"
        elif p.get("invalid"):
            out[t] = "invalid"
        else:
            out[t] = "exists" + (" (redirect)" if t in redir else "")
print(json.dumps(out, ensure_ascii=False, indent=1))
