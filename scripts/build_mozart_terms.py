"""Build the Mozart job vocabulary memo and term choices table.

Evidence priority: live Malagasy page title from cached pt->mg langlinks
(`link-map.json`), the existing Malagasy Mozart stub, then descriptive editorial
Malagasy recorded as `descriptive`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# source_term, pt_bridge, chosen, origin, english_definition, malagasy_definition, reason
TERMS = [
    ("composer", "compositor", "mpamorona feon-kira", "existing_local_article",
     "A person who writes music.", "Olona mamorona feon-kira.",
     "Existing Malagasy article wording for Mozart's occupation."),
    ("music", "música", "mozika", "live_mg_page_langlink",
     "The art of arranging sounds in time.", "Ny kanto mandamina feo ao anatin' ny fotoana.",
     "Live Malagasy page title reached from pt 'Música'."),
    ("musician", "músico", "mpitendry mozika", "descriptive",
     "A person who plays or performs music.", "Olona mitendry na mampiseho mozika.",
     "Descriptive agent noun; no verified single-word page title."),
    ("conductor (maestro)", "maestro", "mpitarika", "descriptive",
     "A person who directs an orchestra or choir.", "Olona mitarika orkestra na amboarampeo.",
     "Descriptive; 'maestro' kept only when quoted as a title."),
    ("opera", "ópera", "ôpera", "descriptive",
     "A dramatic work set to music and sung on stage.", "Asa an-tsehatra misy mozika sy hira.",
     "Transparent loan in Malagasy musical usage; no verified local page."),
    ("symphony", "sinfonia", "symphonia", "descriptive",
     "A large orchestral work, usually in several movements.", "Asa lehibe ho an' ny orkestra, matetika misy ampahany maromaro.",
     "Transparent loan; no verified Malagasy page title."),
    ("concerto", "concerto", "konserto", "descriptive",
     "A work for solo instrument and orchestra.", "Asa ho an' ny zavamaneno tokana sy orkestra.",
     "Loan adapted to Malagasy spelling."),
    ("sonata", "sonata", "sonata", "descriptive",
     "A multi-movement instrumental work.", "Asa amin' ny zavamaneno misy ampahany maromaro.",
     "Established Italian term kept unchanged."),
    ("quartet", "quarteto", "kwartety", "descriptive",
     "A work or ensemble for four performers.", "Asa na tarika misy mpitendry efatra.",
     "Loan adapted to Malagasy spelling."),
    ("sacred music", "música sacra", "mozika masina", "descriptive",
     "Music composed for religious worship.", "Mozika natao ho an' ny fanompoam-pivavahana.",
     "Descriptive composition of two attested words."),
    ("chamber music", "música de câmara", "mozika an-trano", "descriptive",
     "Music for a small ensemble, originally for a room.", "Mozika ho an' ny tarika kely, natao tany amin' ny efitra tamin' ny voalohany.",
     "Descriptive; glossed once."),
    ("Classical period", "Classicismo", "vanim-potoana klasika", "existing_local_article",
     "The Western art-music era of roughly 1750-1820.", "Ny vanim-potoanan' ny mozika klasika tandrefana tokony ho 1750-1820.",
     "Existing article says Mozart worked 'nandritra ny Vanim-potoana Klasika'."),
    ("counterpoint", "contraponto", "fifanandrifian' ny feo", "descriptive",
     "The combination of simultaneous melodic lines.", "Fampiarahana feo mihetsika miaraka.",
     "Descriptive; no verified one-word equivalent."),
    ("fugue", "fuga", "fuga", "descriptive",
     "A contrapuntal composition built on a subject.", "Asa mifototra amin' ny lohahevitra iray miverimberina.",
     "Italian/Latin term used unchanged."),
    ("requiem", "réquiem", "rekviema", "descriptive",
     "A mass for the dead, or music for it.", "Lamesa ho an' ny maty, na ny mozika ho azy.",
     "Loan adapted to Malagasy spelling."),
    ("mass (liturgy)", "missa", "lamesa", "descriptive",
     "The central liturgical celebration of the Mass.", "Ny fotoam-pivavahana fototra atao hoe lamesa.",
     "Descriptive; local liturgical usage unverified."),
    ("aria", "ária", "aria", "descriptive",
     "A self-contained vocal piece in an opera.", "Hira tokana ao anatin' ny ôpera.",
     "Italian term used unchanged."),
    ("orchestra", "orquestra", "orkestra", "descriptive",
     "A large ensemble of instrumentalists.", "Tarika lehibe mpitendry zavamaneno.",
     "Loan adapted to Malagasy spelling."),
    ("virtuoso", "virtuoso", "virtuoso", "descriptive",
     "A performer of outstanding technical skill.", "Mpitendry manana fahaizana ara-teknika ambony.",
     "Italian term used unchanged."),
    ("harpsichord", "cravo", "klavesinina", "live_mg_page_langlink",
     "A keyboard instrument with plucked strings.", "Zavamaneno misy andalan-kitendry sy tadiny kepoka.",
     "Live Malagasy page title reached from pt 'Cravo (instrumento musical)'."),
    ("piano", "piano", "pianô", "live_mg_page_langlink",
     "A keyboard instrument with struck strings.", "Zavamaneno misy andalan-kitendry sy tadiny kapoka.",
     "Live Malagasy page title."),
    ("violin", "violino", "viôlinina", "live_mg_page_langlink",
     "A bowed four-string instrument.", "Zavamaneno misy tadiny efatra tendrena amin' ny lokanga.",
     "Live Malagasy page title."),
    ("viola", "viola", "viôla", "live_mg_page_langlink",
     "A bowed instrument larger than the violin.", "Zavamaneno mitovy amin' ny viôlinina fa lehibe kokoa.",
     "Live Malagasy page title."),
    ("flute", "flauta", "sodina", "live_mg_page_langlink",
     "A woodwind instrument blown across a hole.", "Zavamaneno tsofina.",
     "Live Malagasy page title reached from pt 'Flauta'."),
    ("clarinet", "clarinete", "klarinety", "live_mg_page_langlink",
     "A single-reed woodwind instrument.", "Zavamaneno tsofina misy vitsika tokana.",
     "Live Malagasy page title."),
    ("harp", "harpa", "harpa", "live_mg_page_langlink",
     "A plucked string instrument with a triangular frame.", "Zavamaneno misy tadiny kepoka.",
     "Live Malagasy page title."),
    ("organ", "órgão", "ôrga", "live_mg_page_langlink",
     "A large keyboard instrument with pipes.", "Zavamaneno lehibe misy andalan-kitendry sy fantsona.",
     "Live Malagasy page title reached from pt 'Órgão (instrumento musical)'."),
    ("musical instrument", "instrumento musical", "zavamaneno", "live_mg_page_langlink",
     "An object used to produce music.", "Zavatra ampiasaina hamoahana mozika.",
     "Live Malagasy page title."),
    ("string instrument", "instrumento de cordas", "zavamaneno misy tadiny", "live_mg_page_langlink",
     "An instrument that sounds by vibrating strings.", "Zavamaneno mamoaka feo amin' ny tadiny."),
    ("wind instrument", "instrumento de sopro", "zavamaneno tsofina", "live_mg_page_langlink",
     "An instrument sounded by blowing air.", "Zavamaneno ampiasana fofon' aina."),
    ("keyboard instrument", "instrumento de teclas", "zavamaneno misy andalan-kitendry", "live_mg_page_langlink",
     "An instrument played with a keyboard.", "Zavamaneno ampiasana andalan-kitendry."),
    ("modulation", "modulação", "fifanaraham-peo", "live_mg_page_langlink",
     "A change of key within a piece.", "Fiovan' ny lakile ao anatin' ny asa iray."),
    ("Baroque music", "música barroca", "mozika barôka", "live_mg_page_langlink",
     "Western art music of roughly 1600-1750.", "Mozika klasika tandrefana tokony ho 1600-1750."),
    ("song", "canção", "hira", "live_mg_page_langlink",
     "A short vocal piece.", "Asa feo fohy."),
    ("composition (musical work)", "composição", "feon-kira", "existing_local_article",
     "A piece of music created by a composer.", "Asa mozika noforonin' ny mpamorona."),
    ("score (sheet music)", "partitura", "partitora", "descriptive",
     "Written notation of a musical work.", "Fanoratana ny asa mozika."),
    ("Austria", "Áustria", "Aotrisy", "live_mg_page_langlink",
     "Country in Central Europe.", "Firenena ao Eorôpa Afovoany."),
    ("Salzburg", "Salzburgo", "Salzburg", "live_mg_page_langlink",
     "Austrian city, Mozart's birthplace.", "Tanàna aostriaka, toerana nahaterahan' i Mozart."),
    ("Vienna", "Viena", "Vienna", "live_mg_page_langlink",
     "Capital of Austria.", "Renivohitr' i Aotrisy."),
    ("baptised", "batizado", "batisa", "live_mg_page_langlink",
     "Received Christian baptism.", "Nandray ny batisa kristiana."),
    ("Köchel catalogue", "catálogo Köchel", "Katalôgy Köchel", "descriptive",
     "The thematic catalogue of Mozart's works.", "Katalôgy voarindra amin' ny lohahevitra ny asan' i Mozart."),
]


def main(job: Path) -> int:
    live = set()
    try:
        link_map = json.loads((job / "link-map.json").read_text(encoding="utf-8"))["mappings"]
        live = {r["mg"].lower() for r in link_map.values() if r.get("mg")}
    except FileNotFoundError:
        pass
    records = []
    rows = ["source_term\tpt_bridge\tchosen_expression\torigin"]
    for row in TERMS:
        term, pt, chosen, origin, en_def, mg_def = row[:6]
        reason = row[6] if len(row) > 6 else "Live Malagasy page title or established local spelling."

        evidence = ["term-style-decisions.md"]
        status = "descriptive"
        if chosen.lower() in live:
            status = "verified"
            evidence.append("link-map.json")
        elif origin == "existing_local_article":
            evidence.append("existing.wiki")
        records.append(
            {
                "source_language": "pt",
                "source_term": term,
                "source_sense": en_def,
                "domain": "music",
                "chosen_expression": chosen,
                "english_definition": en_def,
                "malagasy_definition": mg_def,
                "definition_origin": origin,
                "status": status,
                "french_bridge": pt,
                "alternatives_rejected": [],
                "reason": reason,
                "evidence_files": evidence,
            }
        )
        rows.append(f"{term}\t{pt}\t{chosen}\t{origin}")
    (job / "vocabulary.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (job / "term-choices.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"wrote {len(records)} terms")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
