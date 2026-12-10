"""Build the reviewed draft from assembly-v3 with the deliberate merge decisions.

Deterministic coordinator integration:
- drop the English HTML transclusion comment
- keep only the hatnote whose target is a verified Malagasy page
- normalise a stray `Thumb` file option to `thumb`
- restore the See also red links (policy requires live links)
- insert the preserved existing-article image in the linear algebra section
- append the preserved existing-article lead paragraphs (three senses, position
  between arithmetic and geometry, branches of pure mathematics)
Nothing else is reworded; worker prose and citations stay byte-exact.

Usage: python3 scripts/build_final_draft.py JOB
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

KEEP_HATNOTE = "{{lahatsoratra antsipirihany|Aljebra mizotra}}"

EXISTING_LEAD = """Arakaraka ny vanim-potoana sy ny lentan' ny fandalinana heverina, dia izao no azo amariparitana azy:

* ny [[aritmetika]] mivelatra, manitatra amin' ny zavatra sy habe ny kajy mahazatra fanao amin' ny [[isa]];
* ny teôrian' ny fampimirana sy ny maromiantaona;
* hatramin' ny fiandohan' ny taonjato faha-20, ny fandalinana ny rafitra aljebrika (resahina ny aljebra ankapobeny).

Ny sehatra fampiharana ny aljebra dia manomboka amin' ny olana aritmetika, izay misahana ny isa, ka hatrany amin' ireo avy amin' ny [[jeômetria]] toy ny jeômetria analitikan' i [[René Descartes|Descartes]] na ny <u>isa haro</u>. Noho izany, ny aljebra dia manana toerana lehibe eo anelanelan' ny aritmetika sy ny jeômetria, ka ahafahana manitatra sy mampiray ny sehatry ny isa.

Miaraka amin' ny jeômetria, ny fanadihadiana, ny tôpôlôjia, ny fangaro (combinaison) ary ny teôrian' ny isa, ny aljebra dia anisan' ny rantsan' ny matematika madio. Ny ampahan' ny aljebra lazaina hoe fototry ny aljebra dia matetika ianarana any an-tsekoly."""

EXISTING_IMAGE = (
    "[[Sary:Graph (y = 0.5x - 1).svg|vignette|246x246px|"
    "Fanehoana an-tsary ny fampimirana y&nbsp;=&nbsp;0.5x&nbsp;-&nbsp;1]]"
)

SEE_ALSO = """* [[Aljebra mifamadika]]
* [[Aljebra amin' ny solosaina]]
* [[Aljebra ivelany]]
* [[Aljebra F]]
* [[Aljebra jeômetrika]]
* [[Aljebra tsy mampiombona]]
* [[Topi-maso ny aljebra]]
* [[Teôria momba ny fanehoana]]
* [[Tensora]]

"""


def main(job: Path) -> int:
    source = (job / "assembly-v3" / "draft.wiki").read_text(encoding="utf-8")
    text = re.sub(r"<!--.*?-->\n?", "", source, flags=re.S)

    kept = []
    for line in text.splitlines(keepends=True):
        if line.strip().startswith("{{lahatsoratra antsipirihany") and line.strip() != KEEP_HATNOTE:
            continue
        kept.append(line)
    text = "".join(kept)

    text = text.replace("|Thumb|", "|thumb|")

    # See also: replace the de-linked bullet list with live translated links.
    start = text.index("== Jereo koa ==")
    end = text.index("== Loharano ==", start)
    text = text[:start] + "== Jereo koa ==\n\n" + SEE_ALSO + text[end:]

    # Existing image at the head of the linear algebra section.
    marker = "=== Aljebra mizotra ===\n"
    pos = text.index(marker) + len(marker)
    hat = text.find("\n", pos)
    if text[pos:hat].strip() == KEEP_HATNOTE:
        pos = hat + 1
    text = text[:pos] + "\n" + EXISTING_IMAGE + "\n" + text[pos:]

    # Preserved existing-article lead prose, before the definition section.
    anchor = "== Famaritana sy etimôlôjia =="
    text = text.replace(anchor, EXISTING_LEAD + "\n\n" + anchor, 1)

    if not text.endswith("\n"):
        text += "\n"
    (job / "draft.wiki").write_text(text, encoding="utf-8")
    print(f"wrote draft.wiki ({len(text)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
