"""Local mgwiki search probes for likely article titles; read-only evidence."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mgwiki_editor.core import Wiki

QUERIES = [
    "Honshu", "Honshū", "Hokkaido", "Hokkaidō", "Kyushu", "Kyūshū", "Shikoku",
    "Okinawa", "Fuji", "Empire of Japan", "World War II", "National Diet",
    "Prime Minister Japan", "Emperor Japan", "yen", "Sanae Takaichi",
    "Shinkansen", "sumo", "anime", "manga", "Skytree", "Sapporo", "Nagoya",
    "Osaka", "Kyoto", "prefecture", "Ainu", "samurai", "Shinto", "Buddhism Japan",
]


def main() -> int:
    wiki = Wiki()
    site = wiki.site("mg")
    out = {}
    for q in QUERIES:
        data = site.simple_request(
            action="query",
            list="search",
            srsearch=q,
            srlimit="5",
            srnamespace="0",
            formatversion="2",
        ).submit()
        hits = [h["title"] for h in data.get("query", {}).get("search", [])]
        out[q] = hits
    target = Path("runs/japan-en-20261208/evidence/local-search-probes.json")
    target.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(str(target))
    return 0


if __name__ == "__main__":
    sys.exit(main())
