"""Verify additional country-ish local titles; read-only evidence."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mgwiki_editor.core import Wiki

TITLES = [
    "Etazonia", "Rosia", "Tailandy", "Vietnamy", "Filipina", "Malezia",
    "Singaporo", "Brazila", "Però", "Kanadà", "Meksika", "Torkia", "Tiorkia",
    "Okraina", "Pôlônia", "Soeda", "Soisa", "Nôrvezy", "Belzika", "Hôlandy",
    "Frantsa", "Fanjakana Mitambatra", "Aostralia", "Zelandy Vaovao", "India",
    "Indônezia", "Mongôlia", "Mianmara", "Kambôdia", "Laôsy", "Nepaly",
    "Bangladesy", "Pakistàna", "Srilanka", "Israely", "Iràna", "Iràka",
    "Arabia Saodita", "Emirata Arabo Mitambatra", "Ejipta", "Afrika Atsimo",
    "Nizerià", "Kenià", "Etiôpia", "Brazila", "Arzantina", "Silia", "Meksika",
    "Kiobà", "Jamaîka", "Fijy", "Papoa-Ginea-Vaovao", "Papoazia-Ginea-Vaovao",
    "Fuji", "Manga", "Okinawa (nosy)", "Sandam-bola", "Zotra Shinkansen Tokaido",
]


def main() -> int:
    wiki = Wiki()
    site = wiki.site("mg")
    data = site.simple_request(
        action="query", titles="|".join(TITLES), prop="info", formatversion=2
    ).submit()
    target = Path("runs/japan-en-20261208/evidence/additional-titles-raw.json")
    target.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    print(str(target))
    return 0


if __name__ == "__main__":
    sys.exit(main())
