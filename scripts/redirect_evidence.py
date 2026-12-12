"""Read-only redirect evidence through the guarded Wiki transport."""
from __future__ import annotations

import hashlib
import json
import sys

from mgwiki_editor.core import Wiki


def main() -> int:
    lang, title = sys.argv[1], sys.argv[2]
    wiki = Wiki()
    page = wiki.page(lang, title)
    out: dict[str, object] = {"language": lang, "requested": title}
    try:
        out["exists"] = page.exists()
        out["is_redirect"] = page.isRedirectPage()
        rev = page.latest_revision
        out["revision_id"] = rev.revid if rev else None
        out["timestamp"] = str(rev.timestamp) if rev else None
        text = page.get(force=True, get_redirect=True)
        out["text"] = text
        out["sha256"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if out["is_redirect"]:
            target = page.getRedirectTarget()
            out["redirect_target"] = target.title()
            out["target_namespace"] = int(target.namespace())
            ttext = target.get(force=True)
            trev = target.latest_revision
            out["target_revision_id"] = trev.revid if trev else None
            out["target_sha256"] = hashlib.sha256(ttext.encode("utf-8")).hexdigest()
            out["target_chars"] = len(ttext)
    except Exception as exc:  # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
