"""Convert Juice source citation templates to readable Malagasy native bibliography.

Reads a wikitext input, replaces citation templates inside <ref> tags with
semantic prose preserving all populated source fields, converts nested
Webarchive templates, and writes the converted text plus a change map.
No network, no source mutation, no publication.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import mwparserfromhell as mw

MONTHS = {
    "january": "Janoary",
    "february": "Febroary",
    "march": "Martsa",
    "april": "Aprily",
    "may": "Mey",
    "june": "Jona",
    "july": "Jolay",
    "august": "Aogositra",
    "september": "Septambra",
    "october": "Ôktôbra",
    "november": "Nôvambra",
    "december": "Desambra",
    "jan": "Janoary",
    "feb": "Febroary",
    "mar": "Martsa",
    "apr": "Aprily",
    "jun": "Jona",
    "jul": "Jolay",
    "aug": "Aogositra",
    "sep": "Septambra",
    "sept": "Septambra",
    "oct": "Ôktôbra",
    "nov": "Nôvambra",
    "dec": "Desambra",
}

LANG = {
    "en": "anglisy",
    "en-us": "anglisy",
    "en-gb": "anglisy",
    "english": "anglisy",
    "fr": "frantsay",
    "french": "frantsay",
    "mg": "malagasy",
    "de": "alemà",
    "es": "espaniola",
}


def clean(value: object) -> str:
    text = str(value).strip()
    text = re.sub(r"\s+", " ", text)
    return text


def malagasy_date(value: str) -> str:
    text = clean(value)
    iso = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", text)
    if iso:
        year, month, day = iso.groups()
        month_name = MONTHS.get(
            {
                "01": "january",
                "02": "february",
                "03": "march",
                "04": "april",
                "05": "may",
                "06": "june",
                "07": "july",
                "08": "august",
                "09": "september",
                "10": "october",
                "11": "november",
                "12": "december",
            }[month],
            month,
        )
        return f"{int(day)} {month_name} {year}"
    for english, malagasy in MONTHS.items():
        text = re.sub(
            rf"\b{english}\b",
            malagasy,
            text,
            flags=re.IGNORECASE,
        )
    return text


def strip_wikilinks(value: str) -> str:
    code = mw.parse(value)
    for link in code.filter_wikilinks():
        label = str(link.text) if link.text is not None else str(link.title)
        code.replace(link, label)
    return clean(code)


def italic(value: str) -> str:
    value = strip_wikilinks(value)
    value = value.replace("''", "'")
    value = value.rstrip(".")
    return f"''{value}''"


def link(url: str, label: str) -> str:
    label = label.replace("[", "&#91;").replace("]", "&#93;")
    return f"[{url} {label}]"


def authors(params: dict[str, str]) -> str:
    pairs = []
    last_keys = sorted(
        [k for k in params if re.fullmatch(r"last\d*", k)],
        key=lambda k: int(re.sub(r"\D", "", k) or 1),
    )
    for key in last_keys:
        number = re.sub(r"\D", "", key)
        last = params.get(key, "")
        first = params.get(f"first{number}", "") if number else params.get("first", "")
        if not first:
            first = params.get(f"given{number}", "") if number else params.get("given", "")
        if last and first:
            pairs.append(f"{last}, {first}")
        elif last:
            pairs.append(last)
    if pairs:
        return "; ".join(pairs)
    for key in ("vauthors", "authors", "author"):
        if params.get(key):
            return clean(params[key])
    full = []
    for number in range(1, 10):
        value = params.get(f"author{number}", "")
        if value:
            full.append(clean(value))
    return "; ".join(full)


def field(params: dict[str, str], *names: str) -> str:
    for name in names:
        value = params.get(name, "")
        if value:
            return clean(value)
    return ""


def template_params(template: object) -> dict[str, str]:
    params: dict[str, str] = {}
    for param in template.params:
        key = str(param.name).strip().casefold()
        value = clean(param.value)
        if value and key not in params:
            params[key] = value
    return params


def native_citation(template: object) -> str:
    p = template_params(template)
    bits: list[str] = []

    author_text = authors(p)
    if author_text:
        bits.append(author_text if author_text.endswith(".") else author_text + ".")

    title = field(p, "title", "chapter")
    if title:
        if field(p, "chapter") and field(p, "title"):
            chapter_title = italic(field(p, "chapter"))
            book_title = italic(field(p, "title", "encyclopedia"))
            bits.append(f"{chapter_title}, ao amin' ny {book_title}.")
        else:
            url = field(p, "title-url", "chapter-url", "url")
            title_rendered = italic(title)
            if url:
                title_rendered = f"''{link(url, strip_wikilinks(title))}''"
            bits.append(title_rendered + ".")

    work = field(p, "journal", "work", "website", "newspaper", "magazine", "periodical")
    publisher = field(p, "publisher")
    if work:
        bits.append(italic(work) + ".")
    if publisher and publisher != work:
        bits.append(publisher + ".")

    series = field(p, "series")
    if series:
        bits.append(italic(series) + ".")

    edition = field(p, "edition")
    location = field(p, "location")
    if edition or location:
        parts = []
        if edition:
            parts.append(f"Fanontana {edition}")
        if location:
            parts.append(location)
        bits.append(", ".join(parts) + ".")

    date = field(p, "date", "publication-date")
    if date:
        bits.append(malagasy_date(date) + ".")
    elif field(p, "year"):
        bits.append(clean(field(p, "year")) + ".")

    volume = field(p, "volume")
    issue = field(p, "issue")
    pages = field(p, "pages", "page")
    if volume or issue or pages:
        parts = []
        if volume:
            parts.append(f"boky {volume}")
        if issue:
            parts.append(f"laharana {issue}")
        if pages:
            parts.append(f"pejy {pages}")
        bits.append(", ".join(parts) + ".")

    article_number = field(p, "article-number")
    if article_number:
        bits.append(f"lahatsoratra {article_number}.")

    doi = field(p, "doi")
    if doi:
        bits.append(f"{link('https://doi.org/' + doi, 'DOI ' + doi)}.")
        if field(p, "doi-access") == "free":
            bits.append("Azo idirana maimaim-poana ny DOI.")
    for key, label in (("pmid", "PMID"), ("pmc", "PMC"), ("s2cid", "S2CID"), ("bibcode", "Bibcode")):
        value = field(p, key)
        if value:
            bits.append(f"{label} {value}.")
    isbn = field(p, "isbn")
    if isbn:
        bits.append(f"<nowiki>ISBN {isbn}</nowiki>.")
    issn = field(p, "issn")
    if issn:
        bits.append(f"ISSN {issn}.")
    hdl = field(p, "hdl")
    if hdl:
        bits.append(f"HDL {hdl}.")
        if field(p, "hdl-access") == "free":
            bits.append("Azo idirana maimaim-poana ny HDL.")

    url = field(p, "url")
    if url and not title:
        bits.append(link(url, url) + ".")

    access = field(p, "access-date")
    if access:
        bits.append(f"Notsidihina tamin' ny {malagasy_date(access)}.")

    archive_url = field(p, "archive-url")
    archive_date = field(p, "archive-date")
    if archive_url:
        label = "Tahiry"
        if archive_date:
            bits.append(f"[{archive_url} {label}] tamin' ny {malagasy_date(archive_date)}.")
        else:
            bits.append(f"[{archive_url} {label}].")
    status = field(p, "url-status")
    if status == "live":
        bits.append("Mbola mandeha ny rohy tany am-boalohany araka ny loharano.")
    elif status in {"dead", "dead-url"}:
        bits.append("Tsy mandeha intsony ny rohy tany am-boalohany araka ny loharano.")
    if field(p, "url-access") == "subscription":
        bits.append("Mila famandrihana ny fidirana.")
    if field(p, "format"):
        bits.append(f"({field(p, 'format')}).")
    language = field(p, "language")
    if language:
        bits.append(f"Amin' ny teny {LANG.get(language.casefold(), language)}.")

    quote = field(p, "quote")
    if quote:
        bits.append(f"«{quote}»")

    return " ".join(bits).strip()


def convert_webarchive(template: object) -> str:
    p = template_params(template)
    url = field(p, "url")
    date = field(p, "date")
    if not url:
        return ""
    label = f"[{url} Tahiry]"
    if date:
        return f"{label} tamin' ny {malagasy_date(date)}."
    return label + "."


def convert_ref(ref: object, changes: list[dict[str, str]]) -> None:
    contents = str(ref.contents) if ref.contents is not None else ""
    original = contents
    code = mw.parse(contents)
    for template in reversed(code.filter_templates()):
        name = str(template.name).strip().replace("_", " ").casefold()
        name = re.sub(r"^(?:endrika|template)\s*:\s*", "", name).strip()
        if name == "webarchive":
            replacement = convert_webarchive(template)
        elif name == "citation" or name.startswith("cite "):
            replacement = native_citation(template)
        else:
            continue
        code.replace(template, replacement)
    converted = str(code)
    converted = re.sub(
        r"\bRetrieved\s+(\d{1,2}\s+[A-Za-z]+\s+\d{4})",
        lambda m: "Notsidihina tamin' ny " + malagasy_date(m.group(1)),
        converted,
    )
    converted = re.sub(r"\.\.(?=\s|$)", ".", converted)
    if converted != original:
        changes.append({"source": original, "replacement": converted})
        ref.contents = converted


def main() -> int:
    input_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2])
    map_path = Path(sys.argv[3])
    text = input_path.read_text(encoding="utf-8")
    code = mw.parse(text)
    changes: list[dict[str, str]] = []
    for ref in code.filter_tags(matches=lambda t: str(t.tag).strip().casefold() == "ref"):
        if not ref.self_closing:
            convert_ref(ref, changes)
    output_path.write_text(str(code), encoding="utf-8")
    map_path.write_text(
        json.dumps(
            {"schema": 1, "input": str(input_path), "output": str(output_path), "changes": changes},
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    print(f"refs changed: {len(changes)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
