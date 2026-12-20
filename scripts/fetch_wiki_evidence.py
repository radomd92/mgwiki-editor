"""Read-only batched evidence helper using shared guarded Wiki transport."""
from __future__ import annotations
import json, sys
from pathlib import Path
from mgwiki_editor.core import Wiki

def query_pages(wiki, lang, titles):
    site = wiki.site(lang)
    out = {}
    for i in range(0, len(titles), 50):
        batch = titles[i:i+50]
        data = site.simple_request(
            action="query", titles="|".join(batch), prop="revisions",
            rvprop="content", rvslots="main", formatversion=2,
        ).submit()
        for p in data.get("query", {}).get("pages", []):
            if p.get("missing"):
                out[p.get("title")] = {"missing": True, "text": ""}
            else:
                revs = p.get("revisions") or []
                text = ""
                if revs:
                    slots = revs[0].get("slots", {})
                    main = slots.get("main", {})
                    text = main.get("content", "")
                out[p.get("title")] = {"missing": False, "pageid": p.get("pageid"), "ns": p.get("ns"), "text": text}
    return out

def langlinks(wiki, lang, titles, target="mg"):
    site = wiki.site(lang)
    out = {}
    for i in range(0, len(titles), 50):
        batch = titles[i:i+50]
        data = site.simple_request(
            action="query", titles="|".join(batch), prop="langlinks",
            lllang=target, lllimit="max", redirects=1, formatversion=2,
        ).submit()
        q = data.get("query", {})
        redirects = {r.get("from"): r.get("to") for r in q.get("redirects", [])}
        norm = {n.get("from"): n.get("to") for n in q.get("normalized", [])}
        for p in q.get("pages", []):
            t = p.get("title")
            links = p.get("langlinks") or []
            out[t] = {"missing": bool(p.get("missing")), "langlinks": [l.get("title") or l.get("*") for l in links]}
        # map requested forms too if normalized/redirected
        for frm, to in {**norm, **redirects}.items():
            if to in out and frm not in out:
                out[frm] = out[to]
    return out

if __name__ == "__main__":
    mode = sys.argv[1]
    out_path = Path(sys.argv[2])
    raw_titles = sys.argv[3:]
    titles = json.loads(Path(raw_titles[0][1:]).read_text(encoding="utf-8")) if len(raw_titles)==1 and raw_titles[0].startswith("@") else raw_titles
    wiki = Wiki()
    if mode == "mgtext":
        result = query_pages(wiki, "mg", titles)
    elif mode == "langlinks":
        result = langlinks(wiki, "en", titles, "mg")
    elif mode == "mgpages":
        result = query_pages(wiki, "mg", titles)
    elif mode == "entext":
        result = query_pages(wiki, "en", titles)
    else:
        raise SystemExit("unknown mode")
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
