"""Verify infobox dependency templates; read-only."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mgwiki_editor.core import Wiki

TITLES = [
    "Endrika:Ja", "Endrika:Formatnum", "Endrika:Date", "Endrika:Bordure",
    "Endrika:Gouvernement pays", "Endrika:Statistiques pays", "Endrika:Formation pays",
    "Endrika:Langues officielles pays", "Endrika:Coord", "Endrika:Nowrap",
    "Endrika:Lien", "Endrika:Inflation", "Endrika:Reflist",
]


def main() -> int:
    wiki = Wiki()
    data = wiki.site("mg").simple_request(
        action="query", titles="|".join(TITLES), prop="info", formatversion=2
    ).submit()
    out = {p["title"]: not p.get("missing") for p in data["query"]["pages"]}
    Path("/tmp/opencode/japan-infobox-deps.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
