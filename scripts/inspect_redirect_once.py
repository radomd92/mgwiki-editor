"""Read-only redirect inspection through the guarded Wiki transport."""
from __future__ import annotations

import json
import sys

from mgwiki_editor.core import Wiki


def main() -> int:
    lang = sys.argv[1]
    title = sys.argv[2]
    wiki = Wiki()
    page = wiki.page(lang, title)
    out = {"requested": title}
    try:
        out["exists"] = page.exists()
        out["is_redirect"] = page.isRedirectPage()
        if out["is_redirect"]:
            target = page.getRedirectTarget()
            out["redirect_target"] = target.title()
            out["target_ns"] = int(target.namespace())
            try:
                text = target.get(force=True)
                out["target_revision"] = target.latest_revision.revid
                out["target_length"] = len(text)
                out["target_sha256"] = __import__("hashlib").sha256(
                    text.encode("utf-8")
                ).hexdigest()
                out["target_head"] = text[:200]
            except Exception as exc:  # noqa: BLE001
                out["target_error"] = f"{type(exc).__name__}: {exc}"
        else:
            text = page.get(force=True)
            out["revision"] = page.latest_revision.revid
            out["length"] = len(text)
    except Exception as exc:  # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
