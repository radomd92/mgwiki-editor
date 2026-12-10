"""Adapt pinned English source markup to mgwiki-supported wikitext.

Read-only local transformation of a job's source.wiki into an English-language
"adapted" source used for section translation. It does not translate prose and
performs no network operation.

Conversions:
- {{tmath|1=X}} / {{math|X}} / {{mvar|X}} -> <math>X</math>
- {{not a typo|X}} -> X ; {{transliteration|lang|X}} -> ''X''
- {{cbignore}} removed; archive-url/archive-date/url-status params removed
- {{cite book ...}} -> {{citation ...}} (local Cite book stub drops page/ISBN)
- {{efn|...}} -> <ref group="fanamarihana">flattened note</ref>
- {{multiref ...}} / {{harvnb ...}} / {{sfn ...}} -> <ref>short citation text</ref>
- {notelist} -> <references group="fanamarihana"/> ; {reflist} -> <references/>
- refbegin/refend/div col/annotated link/authority control/navboxes -> handled
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

EFN_GROUP = "fanamarihana"

YEAR_RE = re.compile(r"^(?:\d{3,4}[a-z]?|n\.d\.|c\.\s*\d{3,4}|\d{4}s)$")
ARCHIVE_PARAMS = ("archive-url", "archive-date", "url-status", "archiveurl", "archivedate")


def split_top(body: str, sep: str = "|") -> list[str]:
    """Split on a separator at brace/bracket depth zero."""
    parts: list[str] = []
    buf: list[str] = []
    depth_c = depth_b = 0
    i = 0
    while i < len(body):
        ch = body[i]
        pair = body[i : i + 2]
        if pair == "{{":
            depth_c += 1
            buf.append(pair)
            i += 2
            continue
        if pair == "}}":
            depth_c = max(0, depth_c - 1)
            buf.append(pair)
            i += 2
            continue
        if pair == "[[":
            depth_b += 1
            buf.append(pair)
            i += 2
            continue
        if pair == "]]":
            depth_b = max(0, depth_b - 1)
            buf.append(pair)
            i += 2
            continue
        if ch == sep and depth_c == 0 and depth_b == 0:
            parts.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    parts.append("".join(buf))
    return parts


def extract_templates(text: str, names: set[str]):
    """Yield (start, end, name, body) for top-level-ish templates matching names.

    Scans for '{{' and reads the balanced body; returns matches in order.
    """
    i = 0
    n = len(text)
    while i < n - 1:
        if text[i : i + 2] != "{{":
            i += 1
            continue
        j = i + 2
        # read name
        k = j
        while k < n and text[k] not in "|}":
            k += 1
        name = text[j:k].strip().lower()
        if name not in names:
            i += 2
            continue
        # find balanced end
        depth = 0
        m = i
        while m < n - 1:
            if text[m : m + 2] == "{{":
                depth += 1
                m += 2
                continue
            if text[m : m + 2] == "}}":
                depth -= 1
                m += 2
                if depth == 0:
                    break
                continue
            m += 1
        end = m
        body = text[i + 2 : end - 2]
        yield i, end, name, body
        i = end


def replace_templates(text: str, names: set[str], fn) -> str:
    """Replace every matching template once; repeat in case fn leaves new ones."""
    for _ in range(6):
        matches = list(extract_templates(text, names))
        if not matches:
            break
        out = []
        last = 0
        changed = False
        for start, end, name, body in matches:
            out.append(text[last:start])
            repl = fn(name, body)
            out.append(repl)
            last = end
            changed = True
        out.append(text[last:])
        text = "".join(out)
        if not changed:
            break
    return text


def param_value(body: str, key: str) -> str | None:
    for part in split_top(body)[1:]:
        if "=" in part:
            k, _, v = part.partition("=")
            if k.strip().lower() == key:
                return v.strip()
    return None


def first_positional(body: str) -> str:
    for part in split_top(body)[1:]:
        if "=" not in part:
            return part.strip()
    return ""


def format_authors(names: list[str]) -> str:
    names = [n.strip() for n in names if n.strip()]
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    if len(names) == 2:
        return f"{names[0]} & {names[1]}"
    return ", ".join(names[:-1]) + f" & {names[-1]}"


def short_citation(body: str) -> str:
    """Format {{harvnb|...}} or {{sfn|...}} body into readable text."""
    parts = split_top(body)[1:]
    positional: list[str] = []
    named: dict[str, str] = {}
    for part in parts:
        if "=" in part and "http" not in part.split("=", 1)[0]:
            k, _, v = part.partition("=")
            named[k.strip().lower()] = v.strip()
        else:
            positional.append(part.strip())
    year = ""
    authors: list[str] = []
    for tok in positional:
        if YEAR_RE.match(tok):
            year = tok
        else:
            authors.append(tok)
    base = format_authors(authors)
    if year:
        base = f"{base} ({year})" if base else f"({year})"
    loc = None
    for key in ("loc", "at", "p", "page", "pp", "pages"):
        if key in named and named[key]:
            val = named[key]
            if key in ("p", "page"):
                loc = f"p. {val}"
            elif key in ("pp", "pages"):
                loc = f"pp. {val}"
            else:
                loc = val
            break
    if loc:
        base = f"{base}, {loc}" if base else loc
    return base.strip()


def convert_plain(text: str) -> str:
    def multiref_fn(name, body):
        items = split_top(body)[1:]
        rendered = [convert_plain(item) for item in items if item.strip()]
        return "; ".join(r for r in rendered if r)

    text = replace_templates(text, {"multiref"}, multiref_fn)
    text = replace_templates(
        text, {"harvnb", "sfn", "harv"}, lambda name, body: short_citation(body)
    )
    return text


def strip_archive_params(body: str) -> str:
    parts = split_top(body)
    kept = [parts[0]]
    for part in parts[1:]:
        key = part.split("=", 1)[0].strip().lower() if "=" in part else ""
        if key in ARCHIVE_PARAMS or key == "cbignore":
            continue
        kept.append(part)
    return "|".join(kept)


def run(source: str) -> str:
    text = source

    # Simple inline math / typographic templates.
    def math_fn(name, body):
        val = param_value(body, "1")
        if val is None:
            val = first_positional(body)
        return f"<math>{val}</math>"

    text = replace_templates(text, {"tmath", "math", "mvar"}, math_fn)
    text = replace_templates(text, {"not a typo"}, lambda n, b: first_positional(b))
    text = replace_templates(
        text, {"transliteration"}, lambda n, b: "''" + split_top(b)[2] + "''"
    )
    text = text.replace("{{cbignore}}", "")

    # Normalize citation templates: cite book -> citation; strip archive/cbignore.
    drop_keys = set(ARCHIVE_PARAMS) | {"cbignore", "ref", "via", "language"}

    def drop_param(key: str) -> bool:
        return key in drop_keys or bool(
            re.fullmatch(r"(?:author-link\d*|editor\d*-link|title-link|editor-link)", key)
        )

    months = {
        "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
        "july": 7, "august": 8, "september": 9, "october": 10, "november": 11,
        "december": 12,
    }

    def iso_date(value: str) -> str:
        """Normalize English access dates to ISO so CS1 never guesses a format."""
        text = value.strip()
        match = re.fullmatch(r"([A-Za-z]+)\s+(\d{1,2}),\s*(\d{4})", text)
        if match and match.group(1).lower() in months:
            return f"{match.group(3)}-{months[match.group(1).lower()]:02d}-{int(match.group(2)):02d}"
        match = re.fullmatch(r"(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})", text)
        if match and match.group(2).lower() in months:
            return f"{match.group(3)}-{months[match.group(2).lower()]:02d}-{int(match.group(1)):02d}"
        return text

    def cite_fn(name, body):
        parts = split_top(body)
        parts[0] = "citation" if name == "cite book" else name
        kept = [parts[0]]
        for part in parts[1:]:
            key = part.split("=", 1)[0].strip().lower() if "=" in part else ""
            if drop_param(key):
                continue
            if key in {"access-date", "accessdate"} and "=" in part:
                name, _, value = part.partition("=")
                part = name + "=" + iso_date(value)
            kept.append(part)
        return "{{" + "|".join(kept) + "}}"

    text = replace_templates(
        text,
        {"cite book", "cite web", "cite journal", "cite magazine", "cite encyclopedia"},
        cite_fn,
    )

    # Named-reference map for flattening ref reuse inside efn notes.
    namemap: dict[str, str] = {}
    for m in re.finditer(r"<ref\b([^>]*?)(?<!/)>", text, re.S):
        tag = m.group(1)
        name_match = re.search(r'name="([^"]+)"', tag)
        if not name_match:
            continue
        end = text.find("</ref>", m.end())
        if end < 0:
            continue
        inner = text[m.end() : end]
        if "<ref" in inner:  # nested reference: leave the fallback path
            continue
        namemap[name_match.group(1).strip()] = convert_plain(inner)

    def flatten_note(inner: str) -> str:
        # ref with content inside a note -> parenthesised plain citation
        inner = re.sub(
            r"<ref(?:\s+[^>]*)?(?<!/)>(.*?)</ref>",
            lambda m: "(" + convert_plain(m.group(1)).strip() + ")",
            inner,
            flags=re.S,
        )
        # self-closing reuse inside a note -> inline the referenced citation text
        inner = re.sub(
            r'<ref\s+[^>]*?name="([^"]+)"\s*/>',
            lambda m: "(" + namemap.get(m.group(1).strip(), "jereo ny loharano").strip() + ")",
            inner,
        )
        return convert_plain(inner)

    def efn_fn(name, body):
        inner = flatten_note("|".join(split_top(body)[1:]))
        return f'<ref group="{EFN_GROUP}">{inner}</ref>'

    text = replace_templates(text, {"efn"}, efn_fn)

    # Convert citation content already inside <ref> definitions.
    text = re.sub(
        r"<ref((?:\s+[^>]*)?)(?<!/)>(.*?)</ref>",
        lambda m: "<ref" + m.group(1) + ">" + convert_plain(m.group(2)) + "</ref>",
        text,
        flags=re.S,
    )

    # Remaining bare short citations/groupings become footnotes.
    text = replace_templates(
        text, {"multiref"}, lambda n, b: "<ref>" + convert_plain("{{" + b + "}}") + "</ref>"
    )
    text = replace_templates(
        text,
        {"harvnb", "sfn", "harv"},
        lambda n, b: "<ref>" + short_citation(b) + "</ref>",
    )

    # {{multiple image}} -> native 30%-width floating table (no local template).
    def multiple_image_fn(name, body):
        parts = split_top(body)[1:]
        vals: dict[str, str] = {}
        positional: list[str] = []
        for part in parts:
            if "=" in part:
                k, _, v = part.partition("=")
                vals[k.strip().lower()] = v.strip()
            else:
                positional.append(part.strip())
        rows: list[str] = []
        idx = 1
        while f"image{idx}" in vals:
            img = vals[f"image{idx}"]
            alt = vals.get(f"alt{idx}", "")
            caption = vals.get(f"caption{idx}", "")
            file_args = [img, "frameless", "center"]
            if alt:
                file_args.append("alt=" + alt.replace("|", "&#124;"))
            rows.append("|-\n| [[File:" + "|".join(file_args) + "]]")
            if caption:
                rows.append("|-\n| " + caption)
            idx += 1
        footer = vals.get("footer", "")
        if footer:
            rows.append("|-\n| " + footer)
        if not rows:
            return ""
        style = (
            'style="float:right; width:30%; margin:0 0 5px 5px; '
            'font-size:75%; text-align:center; border:1px solid #ccc;"'
        )
        return "\n{| " + style + "\n" + "\n".join(rows) + "\n|}\n"

    text = replace_templates(text, {"multiple image"}, multiple_image_fn)

    # Appendices / navigation.
    text = text.replace("{{notelist}}", f'<references group="{EFN_GROUP}" />')
    text = text.replace("{{reflist}}", "<references />")
    text = re.sub(r"\{\{[Rr]efbegin[^}]*\}\}", "", text)
    text = re.sub(r"\{\{[Rr]efend[^}]*\}\}", "", text)
    text = re.sub(r"\{\{div col[^}]*\}\}", "", text, flags=re.I)
    text = re.sub(r"\{\{annotated link\|([^}|]+)[^}]*\}\}", lambda m: "[[" + m.group(1).strip() + "]]", text)
    text = re.sub(
        r"\{\{(?:Authority control|Subject bar|Portal|Short description|Featured article|pp-vandalism|Use mdy dates)[^}]*\}\}",
        "",
        text,
    )
    # Unsupported navigation/hatnote/sister templates (recorded as omissions).
    for tpl in ("About", "see also", "See also", "Wiktionary", "Wikibooks", "Wikiquote", "EB1911 poster"):
        text = re.sub(r"\{\{" + re.escape(tpl) + r"[^}]*\}\}", "", text)
    # Simple typographic template replacements.
    text = re.sub(r"\{\{circa\|([^}]*)\}\}", lambda m: "c. " + m.group(1).strip(), text)
    text = text.replace("{{em dash}}", "—")
    text = text.replace("{{hyphen}}", "-")
    # Unsupported navboxes.
    text = re.sub(r"\{\{(?:Algebra|Polynomials|Areas of mathematics|Navbox[^|}]*)[^}]*\}\}", "", text)
    return text


def main() -> int:
    job = Path(sys.argv[1])
    src = (job / "source.wiki").read_text(encoding="utf-8")
    out = run(src)
    (job / "source-adapted.wiki").write_text(out, encoding="utf-8")
    print(f"wrote {job/'source-adapted.wiki'} ({len(out)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
