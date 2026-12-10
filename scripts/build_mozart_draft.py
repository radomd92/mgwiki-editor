"""Build the reviewed Mozart draft from assembly-v1 with coordinator merges.

- resolve links inside italic runs and inside editorial notes: mapped -> mg
  target, unmapped -> plain label (no English/pt red links)
- restore See also as live translated red links and add the stub's Biôgrafia
- promote the bibliography heading to level 2
- small infobox polish (dup wording, IPA spelling)
- insert the preserved stub family sentence (children and sister)
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

SEE_ALSO = """* [[Ny fitsidihana lehibe nataon' ny fianakavian' i Mozart]]
* [[Amadeus]]
* [[Katalôgy Köchel]]
* [[Fetibe Salzburg]]
* [[Fikambanana Iraisam-pirenena Mozarteum]]
* [[Mozart sy Salieri]]
* [[Anaran' i Mozart]]
* [[Orkesitra Mozarteum ao Salzburg]]
* [[Biôgrafia]]
"""

FAMILY = ("Ny zanany dia i Karl Thomas Mozart sy i Franz Xaver Wolfgang Mozart; "
          "ny rahavaviny dia i Maria Anna Mozart (Nannerl).")


def main(job: Path) -> int:
    mapping = json.loads((job / "link-map.json").read_text(encoding="utf-8"))["mappings"]
    local = {r["mg"] for r in mapping.values() if r.get("mg")}
    text = (job / "assembly-v1" / "draft.wiki").read_text(encoding="utf-8")

    def resolve(inner: str):
        target, sep, label = inner.partition("|")
        target = target.strip()
        base = target.split("#")[0].strip()
        row = mapping.get(base)
        dest = row.get("mg") if row else None
        lab = label.strip() if sep else target
        return dest, lab

    # Links inside italic runs.
    def italic(m: re.Match[str]) -> str:
        inner = m.group(1)
        dest, lab = resolve(inner)
        if dest:
            return "''[[" + dest + ("|" + lab if lab != dest else "") + "]]''"
        return "''" + lab + "''"

    text = re.sub(r"''\[\[([^\[\]]+)\]\]''", italic, text)

    # Links inside editorial notes.
    def note(m: re.Match[str]) -> str:
        body = m.group(1)

        def rep(mm: re.Match[str]) -> str:
            dest, lab = resolve(mm.group(1))
            if dest:
                return "[[" + dest + ("|" + lab if lab != dest else "") + "]]"
            return lab

        return '<ref group="fanamarihana">' + re.sub(r"\[\[([^\[\]]+)\]\]", rep, body) + "</ref>"

    text = re.sub(r'<ref group="fanamarihana">(.*?)</ref>', note, text, flags=re.S)

    # See also block.
    start = text.index("== Jereo koa ==")
    end = text.index("<references group=\"fanamarihana\" />", start)
    text = text[:start] + "== Jereo koa ==\n\n" + SEE_ALSO + "\n" + text[end:]

    # Bibliography heading level.
    text = text.replace("=== Boky sy lahatsoratra ===", "== Boky sy lahatsoratra ==", 1)

    # Infobox polish.
    text = text.replace("Fasam-pasana Masindahy Marka, [[Aotrisy]] ao [[Vienna]]",
                        "Fasam-pasan' i Masindahy Marka, [[Vienna]]")
    text = text.replace("'''Vanim-potoana:''' Vanim-potoana klasika", "'''Vanim-potoana:''' Klasika")
    text = text.replace("abidia fonetika iraisam-pirenena", "abidy fonetika iraisam-pirenena")

    # Preserve the stub family facts at the end of the relationships section.
    marker = "=== Endrika sy sary ==="
    text = text.replace(marker, FAMILY + "\n\n" + marker, 1)

    (job / "draft.wiki").write_text(text, encoding="utf-8")
    print(f"wrote draft.wiki ({len(text)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
