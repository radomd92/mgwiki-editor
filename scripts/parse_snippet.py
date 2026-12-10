"""Read-only mgwiki action=parse smoke test for a small wikitext snippet."""

from __future__ import annotations

import json
import sys

from mgwiki_editor.core import Wiki


def main() -> int:
    snippet = (
        "Fanamarihana<ref name=\"a\">{{cite book |last=Smith |first=John |year=2020 "
        "|title=Test Book |publisher=Pub |isbn=978-3-16-148410-0 |page=4}}</ref> sy "
        "<ref group=\"fanamarihana\">Naoty iray.</ref> Fikajiana <math>a^2+b^2=c^2</math>.\n\n"
        "== Loharano ==\n<references />\n<references group=\"fanamarihana\" />\n"
    )
    site = Wiki().site("mg")
    data = site.simple_request(
        action="parse",
        text=snippet,
        contentmodel="wikitext",
        prop="text|catlinks|parsewarnings",
        formatversion=2,
    ).submit()
    parsed = data.get("parse", {})
    print(json.dumps({
        "warnings": parsed.get("parsewarnings"),
        "categories": parsed.get("catlinks"),
        "html": parsed.get("text", ""),
    }, ensure_ascii=False, indent=2)[:6000])
    return 0


if __name__ == "__main__":
    sys.exit(main())
