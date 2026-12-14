"""Source-bound translation slots. The model never owns the citation skeleton."""

import re
from collections import Counter

import mwparserfromhell as mw

from .core import GuardError, digest
from .packets import LITERAL_TAGS, MARKER_PREFIX, MARKER_RE
from .wikitext import FILE_PREFIXES, inventory

PREFIX = "<!--MGUNIT:"
BOUNDARY = re.compile(r"(?m)^<!--MGUNIT:([0-9a-f]{12}-[0-9]+)-->")
NUMBER = re.compile(r"[0-9]+(?:[.,][0-9]+)*")
MEASURE = re.compile(r"(?<=\d)\s*(mmHg|kPa|Pa|km|cm|mm|μm|mL|ml|mg|kg|°C|%)(?!\w)")
QUALIFIERS = {
    "negation": (r"not|never|no|without|cannot", r"tsy|tsia|na oviana na oviana"),
    "uncertainty": (r"may|might|possibly|probably|could", r"mety|angamba|azo|inoana"),
}


def _refs(text):
    return [str(t) for t in mw.parse(text).filter_tags() if t.tag.matches("ref")]


def unit_plan(text: str, section: str) -> dict | None:
    """Split only at top-level boundaries; fall back on complex/annotated refs."""
    if PREFIX in text:
        raise GuardError("Reserved translation unit syntax in source.")
    namespace = digest((section + "\0" + text).encode())[:12]
    units, layout, refs = [], [], []
    pending = []

    def flush():
        raw = "".join(pending)
        pending.clear()
        body = raw.strip()
        if not body or body in {"*", "#", ":", ";"}:
            if raw:
                layout.append(raw)
            return
        index = len(units)
        units.append({"id": f"{namespace}-{index + 1}", "text": body})
        layout.extend([raw[: len(raw) - len(raw.lstrip())], index, raw[len(raw.rstrip()) :]])

    code = mw.parse(text)
    # Infobox conversion, categories and navigation-only appendices can require
    # moving/removing whole blocks. Keep these in the existing worker flow.
    if any(
        str(t.name).strip().lower().startswith(("infobox", "reflist", "navbox", "webarchive"))
        for t in code.filter_templates()
    ) or re.search(r"\[\[\s*:?(?:category|sokajy):|<references\b", text, re.I):
        return None
    for node in code.nodes:
        if isinstance(node, mw.nodes.Tag) and node.tag.matches("ref"):
            # Keep prose footnotes in the ordinary worker flow, never hide them.
            if not node.self_closing:
                content = str(node.contents).strip()
                bibliography = re.sub(r"\s*\{\{Page needed[^{}]*}}$", "", content, flags=re.I)
                if not MARKER_RE.fullmatch(bibliography) and not re.fullmatch(
                    r"\[https?://[^\s\]]+ [^\[\]<>]+\]\.?\s*(?:[\w.-]+\.[a-z]+\.?)?",
                    content,
                    re.I,
                ):
                    return None
            flush()
            refs.append(str(node))
            layout.append(str(node))
        elif (
            isinstance(node, mw.nodes.Heading)
            or (
                isinstance(node, mw.nodes.Wikilink)
                and str(node.title).strip().lower().startswith(FILE_PREFIXES)
            )
            or (
                isinstance(node, mw.nodes.Template)
                and node.name.matches(("Multiple image", "Main", "Further", "Details"))
            )
        ):
            flush()
            pending.append(str(node))
            flush()
        elif isinstance(node, mw.nodes.Text):
            # Never split inside links, tables, templates, quotes or decimal numbers.
            pieces = re.split(r"(\r?\n\s*\r?\n|(?<=[.!?]) +(?=[A-Z][a-z]{2,}\b))", str(node))
            for i, piece in enumerate(pieces):
                if i % 2:
                    flush()
                    layout.append(piece)
                else:
                    pending.append(piece)
        else:
            pending.append(str(node))
    flush()
    if not units or refs != _refs(text) or any(MARKER_PREFIX in u["text"] for u in units):
        return None
    if not refs or str(code) != text or not any(MARKER_PREFIX in r for r in refs):
        return None
    return {"schema": 1, "section": section, "units": units, "layout": layout}


def _visible(text):
    return mw.parse(text).strip_code().replace("\xa0", " ")


def _structure(text):
    code = mw.parse(text)
    inv = inventory(text)
    files = Counter(inv["files"])
    for candidate in inv["template_file_candidates"]:
        files[candidate["value"].replace("_", " ")] += 1
    return {
        "files": files,
        "urls": inv["urls"],
        "links": len(inv["links"]) - sum(inv["files"].values()),
        "headings": [h.level for h in code.filter_headings()],
        "literal": [str(t) for t in code.filter_tags() if str(t.tag).lower() in LITERAL_TAGS],
    }


def _normalize(text):
    # Only unquoted, simple text. Never rewrite links, titles, references or markup.
    if any(c in text for c in '"“”«»‘’') or "''" in text or "'" not in text:
        return text
    code = mw.parse(text)
    for node in code.filter_text(recursive=False):
        node.value = re.sub(r"\b(amin|tamin|an|ho an)'(?=ny\b|izao\b)", r"\1' ", node.value)
    return str(code)


def _header(plan):
    return PREFIX + plan["units"][0]["id"].split("-")[0] + "-->"


def compact_reader(plan):
    """One context stream. Zero rows describe boundaries owned by the assembler."""
    lines = [_header(plan)]
    for item in plan["layout"]:
        if isinstance(item, int):
            for i, line in enumerate(plan["units"][item]["text"].split("\n")):
                prefix = str(item + 1) if i == 0 else ""
                lines.append(prefix + "\t" + line[:1000])
                lines.extend("+\t" + line[j : j + 1000] for j in range(1000, len(line), 1000))
        elif item.startswith("<"):
            lines.append("0\t[ref]")
        elif item.strip() or "\n" in item:
            lines.append("0\t" + item.replace("\n", r"\n"))
    return ("\n".join(lines) + "\n").encode()


def _compact_values(plan, response):
    header, _, body = response.partition("\n")
    if header.rstrip("\r") != _header(plan) or PREFIX in body:
        raise GuardError("Wrong section or malformed compact unit header.")
    values = {}
    last = None
    for line in body.removesuffix("\n").split("\n") if body else ():
        key, sep, text = line.partition("\t")
        if not sep or (key in {"", "+"} and not values):
            raise GuardError("Expected unit number and tab or tab-indented continuation.")
        if key == "+":
            values[last][-1] += text
            continue
        if not key:
            values[last].append(text)
            continue
        if not re.fullmatch("[1-9][0-9]{0,8}", key) or int(key) > len(plan["units"]):
            raise GuardError("Invalid compact unit number.")
        last = plan["units"][int(key) - 1]["id"]
        if last in values:
            raise GuardError(f"Duplicate unit number: {key}")
        values[last] = [text]
    return {k: "\n".join(lines).strip() for k, lines in values.items()}


def unit_summary(result):
    sections = []
    for row in result["sections"]:
        summary = {k: row[k] for k in ("section", "total", "changed", "adjacent") if k in row}
        for field in ("retry", "review"):
            if row[field]:
                summary[field] = {k.split("-")[-1]: v for k, v in row[field].items()}
        sections.append(summary)
    return {**result, "sections": sections}


def reconstruct(plan, response: str, *, language="en", terms=()):
    """Return partial progress and targeted retry IDs. No partial article output."""
    rows = {u["id"]: u["text"] for u in plan["units"]}
    compact = response.startswith(_header(plan))
    chunks = BOUNDARY.split("" if compact else response)
    if chunks[0].strip() or (not compact and response.count(PREFIX) != len(chunks) // 2):
        raise GuardError("Malformed unit header or unassigned translation text.")
    values = _compact_values(plan, response) if compact else {}
    retry, review = {}, {}
    for key, body in zip(chunks[1::2], chunks[2::2], strict=True):
        if key not in rows or key in values:
            raise GuardError(f"Unknown or duplicate translation unit: {key}")
        values[key] = body.strip()
    hashes = {k: digest(v.encode()) for k, v in values.items()}
    for key, source in rows.items():
        target = values.get(key, "")
        if not target:
            retry[key] = ["missing"]
            continue
        if MARKER_PREFIX in target or re.search(r"<\s*/?\s*ref\b", target, re.I):
            retry[key] = ["citation supplied by worker"]
            continue
        values[key] = target = _normalize(target)
        before, after = _structure(source), _structure(target)
        changed = [k for k in before if before[k] != after[k]]
        a, b = _visible(source), _visible(target)
        if a.strip() and not b.strip():
            changed.append("empty prose")
        if changed:
            retry[key] = changed
        flags = []
        if Counter(NUMBER.findall(a)) != Counter(NUMBER.findall(b)):
            flags.append("numbers")
        if Counter(MEASURE.findall(a)) != Counter(MEASURE.findall(b)):
            flags.append("units")
        if language == "en":
            for label, (original, translated) in QUALIFIERS.items():
                if re.search(rf"\b({original})\b", a, re.I) and not re.search(
                    rf"\b({translated})\b", b, re.I
                ):
                    flags.append(label)
        if a.strip() == b.strip() and re.search(r"\w{3,}\s+\w{3,}", a):
            flags.append("unchanged prose")
        for term in terms:
            if re.search(rf"(?<!\w){re.escape(term['term'])}(?!\w)", a) and not any(
                option in b for option in term["options"]
            ):
                flags.append({"advisory_term": term})
        if flags:
            review[key] = flags
    report = {
        "section": plan["section"],
        "total": len(rows),
        "retry": retry,
        "review": review,
        "accepted_structure": [k for k in rows if k not in retry],
        "unit_sha256": hashes,
        "response_sha256": digest(response.encode()),
    }
    if retry:
        return None, report
    texts = [values[key] for key in rows]
    output = "".join(texts[x] if isinstance(x, int) else x for x in plan["layout"])
    expected = [x for x in plan["layout"] if isinstance(x, str) and x.lstrip().startswith("<")]
    if _refs(output) != expected or PREFIX in output:
        raise GuardError("Reconstructed reference graph changed; review section markup.")
    return output, report
