"""Bounded read-only intake for en:Japan -> mg title; no writes."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mgwiki_editor.core import Wiki


def main() -> int:
    wiki = Wiki()
    out = {}
    links = wiki.link_targets("en", ["Japan"])
    out["en_langlinks"] = links
    pages = links.get("response", {}).get("query", {}).get("pages", [])
    for page in pages:
        for ll in page.get("langlinks", []):
            if ll.get("lang") == "mg":
                out["mg_title_from_langlinks"] = ll.get("title") or ll.get("*")
    redirect_target = wiki.page("mg", "Japana").getRedirectTarget().title()
    out["japana_redirect_target"] = redirect_target
    snap = wiki.snapshot("mg", redirect_target)
    out["mg_snapshot"] = {k: v for k, v in snap.items() if k != "text"}
    out["mg_text_len"] = len(snap["text"])
    out["mg_text_head"] = snap["text"][:600]
    target = Path("/tmp/opencode/japan-intake.json")
    target.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(str(target))
    return 0


if __name__ == "__main__":
    sys.exit(main())
