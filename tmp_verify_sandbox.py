import hashlib
import json
from pathlib import Path
from mgwiki_editor.core import Wiki

job = Path("runs/backlog-q7748-law-20261210-a2")
title = "Mpikambana:Bot-Jagwar/Lalàna"
wiki = Wiki()
data = wiki.site("mg").simple_request(
    action="query", titles=title, prop="revisions", rvprop="content|ids|timestamp",
    rvslots="main", formatversion=2,
).submit()
p = data["query"]["pages"][0]
rev = p["revisions"][0]
text = rev["slots"]["main"]["content"]
draft = (job / "draft.wiki").read_text(encoding="utf-8")
out = {
    "title": p["title"],
    "revision_id": rev["revid"],
    "timestamp": rev["timestamp"],
    "live_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
    "draft_sha256": hashlib.sha256(draft.encode("utf-8")).hexdigest(),
    "equal": text == draft,
    "live_chars": len(text),
    "draft_chars": len(draft),
}
(job / "evidence/sandbox-verify-api.json").write_text(
    json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(out, ensure_ascii=False, indent=1))
if text != draft:
    for i, (a, b) in enumerate(zip(text, draft)):
        if a != b:
            print("first diff", i, repr(text[i - 40:i + 40]), "VS", repr(draft[i - 40:i + 40]))
            break
    print("tails", repr(text[-40:]), repr(draft[-40:]))
