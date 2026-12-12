"""Compare direct page.get with Wiki.snapshot for the same title (read-only)."""
from __future__ import annotations

import difflib
import hashlib
import json
import sys

from mgwiki_editor.core import Wiki


def info(text: str) -> dict[str, object]:
    return {
        "chars": len(text),
        "bytes": len(text.encode("utf-8")),
        "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
    }


def main() -> int:
    lang, title = sys.argv[1], sys.argv[2]
    wiki = Wiki()
    page = wiki.page(lang, title)
    raw = page.get(force=True)
    snapshot = wiki.snapshot(lang, title)
    out = {
        "direct": info(raw),
        "snapshot": info(snapshot["text"]),
        "revision_id": snapshot["revision_id"],
        "first_difference": None,
        "diff_sample": None,
    }
    if raw != snapshot["text"]:
        for i, (a, b) in enumerate(zip(raw, snapshot["text"])):
            if a != b:
                out["first_difference"] = {
                    "index": i,
                    "direct": repr(raw[max(0, i - 40) : i + 40]),
                    "snapshot": repr(snapshot["text"][max(0, i - 40) : i + 40]),
                }
                break
        diff = list(
            difflib.unified_diff(
                raw.splitlines(), snapshot["text"].splitlines(), n=1, lineterm=""
            )
        )
        out["diff_sample"] = diff[:40]
        out["diff_lines"] = len(diff)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
