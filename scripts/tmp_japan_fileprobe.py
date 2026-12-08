"""Probe mgwiki file metadata for known files; read-only."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mgwiki_editor.core import Wiki

TITLES = ["Sary:Flag of Japan.svg", "Sary:Imperial Seal of Japan.svg", "Sary:Japan-location-cia.png"]


def main() -> int:
    wiki = Wiki()
    for site_key in ("mg", "commons"):
        try:
            if site_key == "mg":
                site = wiki.site("mg")
            else:
                import pywikibot

                site = pywikibot.Site("commons", "commons")
            data = site.simple_request(
                action="query",
                titles="|".join(TITLES),
                prop="imageinfo",
                iiprop="url|mime|size|extmetadata",
                formatversion=2,
            ).submit()
            print(site_key, json.dumps(data, ensure_ascii=False)[:600])
        except Exception as exc:  # noqa: BLE001
            print(site_key, "ERROR", type(exc).__name__, str(exc)[:200])
    return 0


if __name__ == "__main__":
    sys.exit(main())
