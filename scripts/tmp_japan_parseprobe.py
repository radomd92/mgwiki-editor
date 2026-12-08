"""Render small wikitext probes via guarded mgwiki action=parse; read-only."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mgwiki_editor.core import Wiki

PROBE = (
    "A<ref name=\"t\">{{cite web|title=Test title|url=https://example.org/x|"
    "publisher=Example|date=January 1, 2020|access-date=January 2, 2020|language=en}}</ref>"
    " B {{convert|3000|km|mi|abbr=on}} {{as of|2019|lc=y}} "
    "{{nihongo|Emperor Jimmu|神武天皇|Jinmu-tennō}} {{lang|ja|日本}} {{coord|35|41|N|139|46|E}}"
    "<references />"
)


def main() -> int:
    wiki = Wiki()
    data = wiki.site("mg").simple_request(
        action="parse", text=PROBE, contentmodel="wikitext", prop="text|parsewarnings"
    ).submit()
    text = data.get("parse", {}).get("text", "")
    target = Path("/tmp/opencode/japan-parse-probe.json")
    target.write_text(json.dumps(data.get("parse", {}), ensure_ascii=False), encoding="utf-8")
    print(str(target))
    print(json.dumps(data.get("parse", {}).get("parsewarnings", []), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
