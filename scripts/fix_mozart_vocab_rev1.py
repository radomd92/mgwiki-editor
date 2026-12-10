"""Apply the reviewed vocabulary/consistency corrections to the rev1 draft.

Every replacement is explicit (no blind global substitution of protected
contexts). Citations keep their original titles; only section-visible prose,
link labels, image/table captions, external-link descriptions and repeated
first-use glosses are corrected.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPLACEMENTS = [
    # place/person/term label consistency with the linked Malagasy page titles
    ("[[Augsburg|Augsburgo]]", "[[Augsburg]]"),
    ("katedraly ao Augsburgo", "katedraly ao Augsburg"),
    ("[[Rariteny|sintaksy]]", "[[Rariteny|rariteny]]"),
    ("[[Florida|Flórida]]", "[[Florida]]"),
    ("[[Georgia (U.S. state)|Geórgia]]", "[[Georgia (U.S. state)|Georgia]]"),
    ("[[Regensburg|Ratisbona]]", "[[Regensburg]]"),
    ("[[Apôlôna (andriamanitra)|Apolo]]", "[[Apôlôna (andriamanitra)|Apôlôna]]"),
    ("[[Ôvidio|Ovídio]]", "[[Ôvidio|Ôvidio]]"),
    ("[[Litorjia|liturgia]]", "[[Litorjia|litorjia]]"),
    ("[[Madiotanana|borjôazia]]", "[[Madiotanana|madiotanana]]"),
    # wrong-sense link: instrumentation is not the instrument page
    ("[[Zavamaneno|instrumentasiôna]]", "fandrafetana zavamaneno"),
    # institution and work names in visible prose
    ("Biblioteca Nacional da França", "Tranombokim-pirenena Frantsay"),
    ("''A Flauta Mágica''", "''Die Zauberflöte''"),
    ("''Réquiem''", "''Requiem''"),
    ("''Grande Missa em dó menor''", "''Missa'' lehibe ao amin' ny dô minora"),
    ("''Grande Missa''", "''Missa'' lehibe"),
    ("''Missa do Orfanato''", "''Missa'' ho an' ny trano fitaizana"),
    ("''Missa da Coroação''", "''Missa'' ny fanosorana"),
    ("''missa breve''", "''missa brevis''"),
    ("''missa solene''", "''missa solemnis''"),
    ("''Quarteto das Dissonâncias''", "''Kwartety Disonansa''"),
    ("''Marcha dos sacerdotes''", "''Diaben' ny mpisorona''"),
    # external-link descriptions written in Portuguese
    ("''Concerto para Clarinete K. 622''", "''Konserto ho an' ny klarinety K. 622''"),
    ("''Quinteto com clarinete em lá maior K. 581''",
     "''Kinteto misy klarinety ao amin' ny la lehibe K. 581''"),
    ("Partitura malalaka", "Partitora malalaka"),
    ("Partitura sy fandrakitra", "Partitora sy fandrakitra"),
    # adopted loanword spelling inside prose
    ("''libretto''", "libreto"),
    # foreign terms italicised at first use
    ("Mpitendry mozika virtuoso", "Mpitendry mozika ''virtuoso''"),
    ("estetikan' ny Rokoko", "estetikan' ny ''Rokoko''"),
    ("ary ny coda", "ary ny ''coda''"),
    ("dia ny pianoforte", "dia ny ''pianoforte''"),
    # repeated first-use glosses: keep the first, drop later duplicates
    ("konserto (feon-kira ho an' ny zavamaneno solo sy ny orkestra)",
     "konserto"),
    ("konserto (asa mozika ho an' ny zavamaneno tokana miaraka amin' ny orkestra)",
     "konserto"),
    ("kwartety (feon-kira ho an' ny mpitendry efatra)", "kwartety"),
    ("mozika an-trano (mozika natao ho lalaovina ao an-trano)", "mozika an-trano"),
    ("mozika an-trano (mozika ho an' ny efitra kely)", "mozika an-trano"),
    ("mozika an-trano (ny mozika natao ho an' ny efitra kely)", "mozika an-trano"),
    ("fifanandrifian' ny feo (fampifangaroana feo mifanohitra)",
     "fifanandrifian' ny feo"),
    ("fifanandrifian' ny feo (fametrahana feo maro hiara-milalao)",
     "fifanandrifian' ny feo"),
    ("fifanandrifian' ny feo (fampifanindrian' ny andalana feo)",
     "fifanandrifian' ny feo"),
    # bibliography presentation labels (titles, authors and URLs untouched)
    ("]. IN ", "]. Ao amin' ny "),
    ("(org)", "(mpandrindra)"),
    ("Disponível em", "Azo jerena ao amin' ny"),
    ("Acesso 16 ago 2010", "Notsidihina tamin' ny 16 Aogositra 2010"),
    ("Atualizado em 23 de julho, 2009", "Nohavaozina tamin' ny 23 Jolay 2009"),
    ("15ª impressão", "fanontana faha-15"),
]


def main(job: Path) -> int:
    path = job / "draft.wiki"
    text = path.read_text(encoding="utf-8")
    missing = []
    for old, new in REPLACEMENTS:
        if old not in text:
            missing.append(old)
            continue
        text = text.replace(old, new)
    path.write_text(text, encoding="utf-8")
    print("missing:", missing)
    print("bytes:", len(text.encode()))
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
