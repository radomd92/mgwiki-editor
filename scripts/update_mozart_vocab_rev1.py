"""Update the rev1 Mozart vocabulary memo with pinned lookup evidence and the
corrected choices, and add the terms introduced by the consistency review.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

BASE = ["term-choices.tsv", "term-style-decisions.md"]

EVIDENCE = {
    "composer": ["teny-composer.json", "teny-fr-compositeur.json", "dict-en-composer.json",
                 "dict-mg-mpamorona.json", "existing.wiki"],
    "music": ["link-map.json"],
    "musician": ["teny-musician.json", "teny-fr-musicien.json", "dict-en-musician.json",
                 "dict-mg-mpitendry.json"],
    "conductor (maestro)": ["teny-conductor.json", "teny-fr-chef_d'orchestre.json",
                            "dict-en-conductor.json", "dict-mg-mpitarika.json"],
    "opera": ["teny-opera.json", "teny-fr-opéra.json", "dict-en-opera.json",
              "dict-mg-ôpera.json"],
    "symphony": ["teny-symphony.json", "teny-fr-symphonie.json", "dict-en-symphony.json",
                 "dict-mg-symphonia.json"],
    "concerto": ["teny-concerto.json", "teny-fr-concerto.json", "dict-en-concerto.json",
                 "dict-mg-konserto.json"],
    "sonata": ["teny-sonata.json", "teny-fr-sonate.json", "dict-en-sonata.json",
               "dict-mg-sonata.json"],
    "quartet": ["teny-quartet.json", "teny-fr-quatuor.json", "dict-en-quartet.json",
                "dict-mg-kwartety.json"],
    "sacred music": ["teny-fr-messe.json"],
    "chamber music": ["term-style-decisions.md"],
    "Classical period": ["existing.wiki"],
    "counterpoint": ["teny-counterpoint.json", "teny-fr-contrepoint.json",
                     "dict-en-counterpoint.json"],
    "fugue": ["teny-fugue.json", "teny-fr-fugue.json", "dict-en-fugue.json"],
    "requiem": ["teny-requiem.json", "teny-fr-requiem.json", "dict-en-requiem.json",
                "dict-mg-rekviema.json"],
    "mass (liturgy)": ["teny-mass.json", "teny-fr-messe.json", "dict-en-mass.json",
                       "dict-mg-lamesa.json"],
    "aria": ["teny-aria.json", "teny-fr-aria.json", "dict-en-aria.json",
             "dict-mg-aria.json"],
    "orchestra": ["teny-orchestra.json", "teny-fr-orchestre.json", "dict-en-orchestra.json",
                  "dict-mg-orkestra.json"],
    "virtuoso": ["teny-virtuoso.json", "teny-fr-virtuose.json", "dict-en-virtuoso.json",
                 "dict-mg-virtuoso.json"],
    "harpsichord": ["link-map.json"],
    "piano": ["link-map.json"],
    "violin": ["link-map.json"],
    "viola": ["link-map.json"],
    "flute": ["link-map.json"],
    "clarinet": ["link-map.json"],
    "harp": ["link-map.json"],
    "organ": ["link-map.json"],
    "musical instrument": ["link-map.json"],
    "string instrument": ["link-map.json"],
    "wind instrument": ["link-map.json"],
    "keyboard instrument": ["link-map.json"],
    "modulation": ["link-map.json"],
    "Baroque music": ["link-map.json"],
    "song": ["link-map.json"],
    "composition (musical work)": ["existing.wiki"],
    "score (sheet music)": ["dict-mg-partitora.json", "teny-fr-partition.json"],
    "Austria": ["link-map.json"],
    "Salzburg": ["link-map.json"],
    "Vienna": ["link-map.json"],
    "baptised": ["link-map.json"],
    "Köchel catalogue": ["term-style-decisions.md"],
}

NEW = [
    {
        "source_language": "pt",
        "source_term": "syntax (musical)",
        "source_sense": "The ordering rules of musical phrases; the article uses the word for musical syntax.",
        "domain": "music",
        "chosen_expression": "rariteny",
        "english_definition": "A set of rules that govern how words are combined to form phrases and sentences.",
        "malagasy_definition": "Fitsipika mandamina ny fampifandraisana ny teny ho fehezanteny; ampiasaina amin' ny mozika ho fanoharana ny fandaminana ny andalana feo.",
        "definition_origin": "dictionary",
        "status": "verified",
        "french_bridge": "syntaxe",
        "alternatives_rejected": ["sintaksy", "rafitra feo"],
        "reason": "Malagasy Wiktionary entry and Tenymalagasy fr hit both give 'rariteny'; the previous Portuguese-shaped label 'sintaksy' is rejected.",
        "evidence_files": ["teny-fr-syntaxe.json", "dict-en-syntax.json", "dict-mg-rariteny.json", "link-map.json"],
    },
    {
        "source_language": "pt",
        "source_term": "liturgy",
        "source_sense": "The prescribed public worship rites of the Church.",
        "domain": "religion",
        "chosen_expression": "litorjia",
        "english_definition": "A predetermined or prescribed set of rituals performed by a religion, or the official worship service of the Christian church.",
        "malagasy_definition": "Ny fitambaran' ny fombafomba sy vavaka voatondro ho an' ny fanompoam-pivavahana.",
        "definition_origin": "dictionary",
        "status": "verified",
        "french_bridge": "liturgie",
        "alternatives_rejected": ["liturgia", "litorijia"],
        "reason": "Live Malagasy page title and its headword synonyms; the Portuguese-shaped 'liturgia' is rejected in prose.",
        "evidence_files": ["teny-liturgy.json", "teny-fr-liturgie.json", "dict-en-liturgy.json", "link-map.json"],
    },
    {
        "source_language": "pt",
        "source_term": "bourgeoisie",
        "source_sense": "The propertied middle class.",
        "domain": "society",
        "chosen_expression": "madiotanana",
        "english_definition": "A class of citizens who were wealthier members of the third estate; the capitalist class.",
        "malagasy_definition": "Sarangam-pirahamonina ambony sy antonony ahitana olona manana tambajotra ara-piarahamonina sy ara-kolontsaina ary ara-bola.",
        "definition_origin": "dictionary",
        "status": "verified",
        "french_bridge": "bourgeoisie",
        "alternatives_rejected": ["borjôazia", "horita"],
        "reason": "Live Malagasy page title; the loan 'borjôazia' competed in the same sentence and is rejected for the running label.",
        "evidence_files": ["teny-bourgeoisie.json", "teny-fr-bourgeoisie.json", "dict-en-bourgeoisie.json", "link-map.json"],
    },
    {
        "source_language": "pt",
        "source_term": "instrumentation (orchestration)",
        "source_sense": "The arrangement of a composition for a combination of instruments.",
        "domain": "music",
        "chosen_expression": "fandrafetana zavamaneno",
        "english_definition": "The arrangement of a musical composition for performance by a number of different instruments.",
        "malagasy_definition": "Fandaminana ny asa mozika ho an' ny fitambaran-javamaneno samihafa.",
        "definition_origin": "dictionary",
        "status": "descriptive",
        "french_bridge": "instrumentation",
        "alternatives_rejected": ["instrumentasiôna", "fizarana zavamaneno"],
        "reason": "The existing link pointed at 'Zavamaneno' (an instrument), a different sense; the label is now a descriptive Malagasy phrase and the wrong-sense link is removed.",
        "evidence_files": ["teny-instrumentation.json", "teny-fr-instrumentation.json", "dict-en-instrumentation.json"],
    },
    {
        "source_language": "pt",
        "source_term": "score (sheet music)",
        "source_sense": "Written notation of a musical work.",
        "domain": "music",
        "chosen_expression": "partitora",
        "english_definition": "Written notation showing all the parts of a musical composition.",
        "malagasy_definition": "Fanoratana ny asa mozika hita maso, misy ny feo rehetra.",
        "definition_origin": "editorial_simple_english",
        "status": "descriptive",
        "french_bridge": "partition",
        "alternatives_rejected": ["partitura", "taratasy mozika"],
        "reason": "No Malagasy dictionary or page hit; one adapted loan is used consistently ('partitora'), replacing the Portuguese-shaped 'partitura'.",
        "evidence_files": ["dict-mg-partitora.json", "term-style-decisions.md"],
    },
    {
        "source_language": "it",
        "source_term": "libretto",
        "source_sense": "The text of an opera or other vocal work.",
        "domain": "music",
        "chosen_expression": "libreto",
        "english_definition": "The text of an opera or other long vocal work.",
        "malagasy_definition": "Ny lahatsoratry ny ôpera na asa feo lava hafa.",
        "definition_origin": "editorial_simple_english",
        "status": "descriptive",
        "french_bridge": "livret",
        "alternatives_rejected": ["libretto"],
        "reason": "One adapted loan used consistently in prose; the Italian form is kept only in file names.",
        "evidence_files": ["term-style-decisions.md"],
    },
]


def main(job: Path) -> int:
    path = job / "vocabulary.json"
    records = json.loads(path.read_text(encoding="utf-8"))
    evidence_dir = job / "evidence"
    missing = []
    for record in records:
        extra = EVIDENCE.get(record["source_term"], [])
        files = list(dict.fromkeys(BASE + extra + record.get("evidence_files", [])))
        kept = []
        for name in files:
            if name == "term-style-decisions.md" or (evidence_dir / name).is_file() or (job / name).is_file():
                kept.append(name)
            else:
                missing.append((record["source_term"], name))
        record["evidence_files"] = sorted(set(kept))
        if record["source_term"] == "mass (liturgy)":
            record["status"] = "verified"
            record["reason"] = "Malagasy Wiktionary entry defines 'lamesa' as the Catholic worship service; the musical mass is named from it."
    for record in NEW:
        record["evidence_files"] = sorted(set(
            BASE + [n for n in record["evidence_files"]
                    if (evidence_dir / n).is_file() or (job / n).is_file()]
        ))
        records.append(record)
    path.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("records:", len(records), "missing evidence:", missing)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
