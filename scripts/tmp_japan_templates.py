"""Check local template/page existence via guarded Wiki API; read-only."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mgwiki_editor.core import Wiki

TITLES = [
    "Template:Cite web", "Template:Cite book", "Template:Cite journal",
    "Template:Cite news", "Template:Convert", "Template:Coord",
    "Template:Infobox country", "Template:Infobox_pays", "Template:Reflist",
    "Template:Notelist", "Template:Lang", "Template:Transliteration",
    "Template:Nihongo", "Template:Nihongo2", "Template:Multiple image",
    "Template:Sister project links", "Template:Authority control",
    "Template:Portal", "Template:Navboxes", "Template:Japan topics",
    "Template:Clear", "Template:As of", "Template:Legend", "Template:Efn",
    "Template:Gloss", "Template:Plainlist", "Template:Ubl", "Template:Parabr",
    "Template:Center", "Template:TOC limit", "Template:See also",
    "Template:Main", "Template:Further", "Template:For timeline",
    "Template:Color box", "Template:Shy", "Template:Pb", "Template:Circa",
    "Template:DecreaseNeutral", "Template:Increase", "Template:Decrease",
    "Template:IPA", "Template:Nowrap", "Template:Anchor", "Template:Short description",
    "Template:Largest cities of Japan", "Template:Japan Regions and Prefectures Labelled Map",
    "Module:Citation/CS1", "Template:Lahatsoratra antsipirihany",
    "Tokyo", "Honshu", "Hokkaido", "Kyushu", "Shikoku", "Okinawa Island",
    "Mount Fuji", "Naruhito", "Sanae Takaichi", "National Diet", "Japanese language",
    "Japanese yen", "Empire of Japan", "World War II", "Tokyo Skytree", "Sumo",
]


def main() -> int:
    wiki = Wiki()
    site = wiki.site("mg")
    out = {}
    for i in range(0, len(TITLES), 50):
        batch = TITLES[i : i + 50]
        data = site.simple_request(
            action="query",
            titles="|".join(batch),
            prop="info",
            formatversion=2,
        ).submit()
        for page in data.get("query", {}).get("pages", []):
            out[page["title"]] = {"missing": page.get("missing", False), "ns": page.get("ns")}
    target = Path("/tmp/opencode/japan-templates.json")
    target.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(str(target), len(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
