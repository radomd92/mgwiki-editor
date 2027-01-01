"""Local template candidates for editorial verification, never parameter mappings."""

import re

import mwparserfromhell as mw

_CANDIDATES = {
    "Infobox firenena": {"infobox country", "infobox pays", "ficha de país", "infobox firenena"},
    "Infobox fiteny": {"infobox language", "infobox langue", "ficha de idioma", "infobox fiteny"},
    "Infobox olona": {
        "infobox person", "infobox biographie", "ficha de persona", "infobox olona",
        "infobox scientist", "infobox writer", "infobox officeholder", "infobox royalty",
    },
    "Infobox tanàna": {"infobox city", "infobox ville", "ficha de ciudad", "infobox tanàna"},
}
_BY_ALIAS = {alias: name for name, aliases in _CANDIDATES.items() for alias in aliases}


def _lead_names(text: str):
    lead = re.split(r"(?m)^==[^=]", text, maxsplit=1)[0]
    for template in mw.parse(lead).filter_templates(recursive=False):
        name = str(template.name.strip_code()).replace("_", " ").strip()
        yield re.sub(r"^(?:template|endrika|modèle|plantilla)\s*:\s*", "", name, flags=re.I)


def candidate(source: str, existing: str, *, article_title: str = "") -> str | None:
    """Prefer a recognized subject; retain other local infobox names as lookup hints."""
    # City-states can have a city box or only a hand-built table in both leads.
    if article_title in {"Singaporo", "Mônakô", "Vatikàna"}:
        return "Infobox firenena"
    recognized = fallback = None
    for text, local in ((source, False), (existing, True)):
        for name in _lead_names(text):
            key = " ".join(name.casefold().split())
            mapped = _BY_ALIAS.get(key)
            if mapped == "Infobox firenena":
                return mapped
            if mapped:
                recognized = recognized or mapped
            if local and re.fullmatch(r"infobox [\w '’()-]{1,80}", name, re.I):
                fallback = fallback or name
    return recognized or fallback


def uses_candidate(text: str, name: str) -> bool:
    # MediaWiki capitalizes the first letter only.
    return any(t[:1].upper() + t[1:] == name[:1].upper() + name[1:] for t in _lead_names(text))
