import json
import re
from pathlib import Path
from mgwiki_editor.core import Wiki

job = Path("runs/backlog-q7748-law-20261210-a2")
names = sorted({
    m.group(1).strip()
    for m in re.finditer(r"File:([^|\]]+)", (job / "draft.wiki").read_text(encoding="utf-8"))
})
wiki = Wiki()
out = {}
for i in range(0, len(names), 20):
    chunk = names[i:i + 20]
    data = wiki.site("mg").simple_request(
        action="query",
        titles="|".join("File:" + n for n in chunk),
        prop="imageinfo",
        iiprop="url|mime|size",
        formatversion=2,
    ).submit()
    pages = data["query"]["pages"]
    by_name = {}
    for p in pages:
        by_name[p["title"].split(":", 1)[-1]] = p
    for n in chunk:
        p = by_name.get(n)
        if p is None:
            out[n] = {"status": "unresolved"}
        elif p.get("imageinfo"):
            ii = p["imageinfo"][0]
            repo = p.get("imagerepository")
            out[n] = {"status": "shared" if repo == "shared" else "local",
                      "mime": ii.get("mime"), "url": ii.get("url"),
                      "descriptionurl": ii.get("descriptionurl")}
        else:
            out[n] = {"status": "missing"}
(job / "evidence/image-existence.json").write_text(
    json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: v.get("status") for k, v in out.items()}, ensure_ascii=False, indent=1))
