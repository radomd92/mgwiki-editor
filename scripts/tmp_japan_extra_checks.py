"""Verify extra Commons files + existing-article local titles; read-only evidence."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mgwiki_editor.core import Wiki

FILES = [
    "Emperor Naruhito 20250611 (54582524056, cropped).jpg",
    "Sanae Takaichi portrait (HD) (cropped).jpg",
    "Itsukushima Gate.jpg",
    "230128_Kamakura_Daibutsu_Japan04s3.jpg",
    "The Great Wave off Kanagawa.jpg",
    "150504 Ritsurin Park Takamatsu Kagawa pref Japan01s3.jpg",
    "Flag of Japan.svg",
    "Imperial Seal of Japan.svg",
    "Japan (orthographic projection).svg",
]

TITLES = [
    "Korea Atsimo", "Korea Avaratra", "Rosia", "Etazonia", "Honshu", "Hokkaido",
    "Kyushu", "Shikoku", "Yen", "dôlara", "eorô", "Siberia", "Japôney",
    "Jimmu", "Ady Lehibe Faharoa", "Sintôisma", "Bodisma",
    "Mpanjakan'i Japana", "Praiminisitr'i Japana", "Fanjakana entin'antenimiera",
    "Faneva ny Japana", "Sainan'ny Japana", "Tanànan'ny Japana", "Fiteny japôney",
    "Azia", "Tamba-nosy", "Fitenim-pirenena", "Firenena Mikambana", "Loka Nobel",
    "Ranomasimbe Pasifika", "Volana", "Homamiadana", "Tokyo", "Firenena",
    "Renivohitra", "Tangoro-nosy",
]


def main() -> int:
    wiki = Wiki()
    mg = wiki.site("mg")
    fdata = mg.simple_request(
        action="query",
        titles="|".join("Sary:" + f for f in FILES),
        prop="imageinfo",
        iiprop="url|mime|size|extmetadata",
        formatversion=2,
    ).submit()
    out = {"files": fdata}
    tdata = mg.simple_request(
        action="query", titles="|".join(TITLES), prop="info", formatversion=2
    ).submit()
    out["titles"] = tdata
    target = Path("runs/japan-en-20261208/evidence/extra-files-titles-raw.json")
    target.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(str(target))
    return 0


if __name__ == "__main__":
    sys.exit(main())
