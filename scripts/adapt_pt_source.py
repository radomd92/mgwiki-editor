"""Adapt the pinned Portuguese Mozart source to mgwiki-supported wikitext.

Offline transformation only (no network, no prose translation):
- {{Info/Biografia}} -> native floating infobox table (local template needs
  Wikidata images and numeric-only 'asa', so a table is used)
- {{dni}}, {{morte}}, {{dtlink}} -> Malagasy dates
- {{nota de rodapé}} -> <ref group="fanamarihana">
- {{notas}} -> <references group="fanamarihana"/> ; {{Referências}} -> <references/>
- {{Artigo principal}} -> {{lahatsoratra antsipirihany}} only when the target has
  a verified mg page (otherwise the hatnote stays for coordinator review)
- pt citation templates -> {{citation}} with English params; archive params dropped
- {{link|lang|2=url|3=label}} -> [url label]
- {{Áudio simples}}/{{Audio}} -> removed (no local audio template)
- navboxes, authority control, portals, Correlatos, Artigo destacado,
  DEFAULTSORT -> removed
- [[Ficheiro:]]/[[Imagem:]] -> [[File:]] ; [[scores:...]] -> imslp external link
- archive.org/web.archive.org external links removed, label kept

Usage: python3 scripts/adapt_pt_source.py JOB
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

MONTHS = [
    "Janoary", "Febroary", "Martsa", "Aprily", "Mey", "Jona",
    "Jolay", "Aogositra", "Septambra", "Oktobra", "Novambra", "Desambra",
]

ARCHIVE_HOSTS = re.compile(
    r"(?i)^https?://(?:[a-z0-9.-]*\.)?"
    r"(?:archive\.org|web\.archive\.org|archive\.today|archive\.is|archive\.fo|"
    r"archive\.ph|archive\.li|archive\.md|archive\.vn|ghostarchive\.org)/"
)


def split_top(body: str, sep: str = "|") -> list[str]:
    parts, buf = [], []
    depth_c = depth_b = 0
    i = 0
    while i < len(body):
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
        if body[i] == sep and depth_c == 0 and depth_b == 0:
            parts.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(body[i])
        i += 1
    parts.append("".join(buf))
    return parts


def extract(text: str, names: set[str]):
    i, n = 0, len(text)
    while i < n - 1:
        if text[i : i + 2] != "{{":
            i += 1
            continue
        j = i + 2
        k = j
        while k < n and text[k] not in "|}":
            k += 1
        name = re.sub(r"\s+", " ", text[j:k].strip()).lower()
        if name not in names:
            i += 2
            continue
        depth, m = 0, i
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
        yield i, m, name, text[i + 2 : m - 2]
        i = m


def replace_templates(text: str, names: set[str], fn, rounds: int = 6) -> str:
    for _ in range(rounds):
        found = list(extract(text, names))
        if not found:
            break
        out, last = [], 0
        for start, end, name, body in found:
            out.append(text[last:start])
            out.append(fn(name, body))
            last = end
        out.append(text[last:])
        text = "".join(out)
    return text


def params(body: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for part in split_top(body)[1:]:
        if "=" in part:
            key, _, value = part.partition("=")
            out[key.strip().lower()] = value.strip()
    return out


def pt_date(day: str, month: str, year: str) -> str:
    try:
        idx = int(month)
    except ValueError:
        return f"{day} {month} {year}"
    if not 1 <= idx <= 12:
        return f"{day} {month} {year}"
    return f"{int(day)} {MONTHS[idx - 1]} {year}"


MONTH_PT = {
    "janeiro": 1, "fevereiro": 2, "março": 3, "marco": 3, "abril": 4,
    "maio": 5, "junho": 6, "julho": 7, "agosto": 8, "setembro": 9,
    "outubro": 10, "novembro": 11, "dezembro": 12,
}


def iso_access(value: str) -> str:
    value = value.strip()
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", value)
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", value)
    if m:
        return value
    m = re.fullmatch(r"(\d{1,2})\s+de\s+([A-Za-zçãé]+)\s+de\s+(\d{4})", value, re.I)
    if m and m.group(2).lower() in MONTH_PT:
        return f"{m.group(3)}-{MONTH_PT[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"
    return value


CITE_DROP = {
    "arquivourl", "arquivodata", "urlmorta", "acessodata", "acessodata",
    "autorlink", "ultimo", "primeiro", "data", "formato", "língua", "lingua",
    "idioma", "publicado", "via", "local", "editora", "ano", "páginas",
    "pagina", "página", "capitulo", "capítulo", "isbn", "sobrenome", "nome",
    "titulo", "título", "url", "volume", "número", "numero", "issn", "doi",
}


def citation(name: str, body: str) -> str:
    p = params(body)
    out = ["citation"]
    last = p.get("sobrenome") or p.get("ultimo") or ""
    first = p.get("nome") or p.get("primeiro") or ""
    title = p.get("título") or p.get("titulo") or ""
    if last:
        out.append(f"last={last}")
    if first:
        out.append(f"first={first}")
    if title:
        out.append(f"title={title}")
    if p.get("url"):
        out.append(f"url={p['url']}")
    if p.get("publicado") or p.get("website"):
        out.append(f"website={p.get('publicado') or p.get('website')}")
    if p.get("editora"):
        out.append(f"publisher={p['editora']}")
    if p.get("local"):
        out.append(f"location={p['local']}")
    if p.get("ano") or p.get("data"):
        out.append(f"date={p.get('ano') or p.get('data')}")
    if p.get("isbn"):
        out.append(f"isbn={p['isbn']}")
    pages_all = p.get("páginas") or p.get("paginas")
    page_one = p.get("página") or p.get("pagina")
    if pages_all:
        out.append(f"pages={pages_all}")
    if page_one:
        out.append(f"page={page_one}")
    chapter = p.get("capítulo") or p.get("capitulo")
    if chapter:
        out.append(f"chapter={chapter}")
    if p.get("acessodata"):
        out.append(f"access-date={iso_access(p['acessodata'])}")
    if name.startswith("citar web") or name == "citar web":
        pass
    return "{{" + " |".join(out) + "}}"


def horizontal_list(value: str) -> str:
    items = [x.strip().lstrip("*").strip() for x in split_top(value, "\n") if x.strip()]
    if not items:
        return value.strip()
    return "<br />".join(items)


def infobox(body: str) -> str:
    p = params(body)
    name = p.get("nome", "Wolfgang Amadeus Mozart")
    rows = []
    rows.append(f"| '''{name}'''")
    if p.get("imagem"):
        size = p.get("imagem_tamanho", "260px")
        rows.append(f"| [[File:{p['imagem']}|{size}|center]]")
    if p.get("legenda"):
        rows.append(f"| ''{p['legenda']}''")
    if p.get("nome_completo"):
        rows.append(f"| '''Anarana feno:''' {p['nome_completo']}")

    born = p.get("nascimento_data", "")
    born = re.sub(r"\{\{dni\|(\d+)\|(\d+)\|(\d+)[^}]*\}\}", lambda m: pt_date(*m.groups()), born)
    born_city = p.get("nascimento_cidade", "")
    if born:
        rows.append(f"| '''Teraka:''' {born}" + (f", {born_city}" if born_city else ""))

    died = p.get("morte_data", "")
    died = re.sub(r"\{\{morte\|(\d+)\|(\d+)\|(\d+)[^}]*\}\}", lambda m: pt_date(*m.groups()), died)
    died_local = p.get("morte_local", "")
    if died:
        rows.append(f"| '''Maty:''' {died}" + (f", {died_local}" if died_local else ""))

    if p.get("sepultamento"):
        rows.append(f"| '''Fasana:''' {p['sepultamento']}")
    if p.get("ocupação") or p.get("ocupacao"):
        rows.append("| '''Asa:''' " + horizontal_list(p.get("ocupação") or p.get("ocupacao", "")))
    if p.get("instrumento"):
        rows.append("| '''Fitaovana:''' " + horizontal_list(p["instrumento"]))
    if p.get("período_musical") or p.get("periodo_musical"):
        rows.append(
            "| '''Vanim-potoana:''' "
            + (p.get("período_musical") or p.get("periodo_musical", ""))
        )
    if p.get("afiliações") or p.get("afiliacoes"):
        rows.append("| '''Fikambanana:''' " + (p.get("afiliações") or p.get("afiliacoes", "")))
    style = (
        'style="float:right; width:30%; margin:0 0 5px 5px; font-size:90%; '
        'text-align:center; border:1px solid #ccc;"'
    )
    return "\n{| " + style + "\n|-\n" + "\n|-\n".join(rows) + "\n|}\n"


def strip_archive_links(text: str) -> str:
    def repl(m: re.Match[str]) -> str:
        url, label = m.group(1), m.group(2).strip()
        if ARCHIVE_HOSTS.match(url):
            return label
        return m.group(0)

    return re.sub(r"\[(https?://[^\s\]]+)(?:\s+([^\]]*))?\]", repl, text)


def run(source: str, mapping: dict[str, str]) -> str:
    text = source

    # Infobox and simple date templates.
    text = replace_templates(text, {"info/biografia"}, lambda n, b: infobox(b))
    text = replace_templates(
        text,
        {"dni", "morte", "dtlink"},
        lambda n, b: pt_date(*split_top(b)[1:4]) if len(split_top(b)) >= 4 else b,
    )

    # Notes and references.
    text = replace_templates(
        text,
        {"nota de rodapé", "nota de rodape"},
        lambda n, b: '<ref group="fanamarihana">'
        + "|".join(split_top(b)[1:]).strip()
        + "</ref>",
    )
    text = text.replace("{{notas}}", '<references group="fanamarihana" />')
    text = text.replace("{{Notas}}", '<references group="fanamarihana" />')
    text = re.sub(r"\{\{[Rr]eferências[^}]*\}\}", "<references />", text)

    # Citations.
    text = replace_templates(
        text,
        {"citar web", "citar livro", "citar periódico", "citar periodico",
         "citar enciclopédia", "citar enciclopedia", "citar notícia",
         "citar noticia", "citar revista"},
        lambda n, b: citation(n, b),
    )

    # Main-article hatnote: convert only verified targets.
    def main_fn(name: str, body: str) -> str:
        targets = [t for t in re.split(r"\|", body)[1:] if t.strip()]
        chosen = [mapping[t.strip()] for t in targets if t.strip() in mapping]
        if not chosen:
            return ""
        return "\n".join("{{lahatsoratra antsipirihany|" + c + "}}" for c in chosen)

    text = replace_templates(text, {"artigo principal"}, main_fn)

    # External link template.
    def link_fn(name: str, body: str) -> str:
        parts = split_top(body)[1:]
        url = ""
        label = ""
        for part in parts:
            if part.strip().startswith("2="):
                url = part.split("=", 1)[1].strip()
            elif part.strip().startswith("3="):
                label = part.split("=", 1)[1].strip()
            elif part.strip().startswith("1="):
                continue
            elif part.strip() and not part.strip().startswith(("1=", "2=", "3=")):
                if not url and part.strip().startswith("http"):
                    url = part.strip()
        return f"[{url} {label}]" if url and label else (url or label)

    text = replace_templates(text, {"link"}, link_fn)

    # Audio: keep the IPA/visible label (no local audio template).
    def audio_fn(name: str, body: str) -> str:
        parts = split_top(body)
        if name == "audio" and len(parts) > 2:
            return parts[2].strip()
        return ""

    text = replace_templates(text, {"audio"}, audio_fn)

    # Removed media/navigation/maintenance templates.
    for tpl in ("áudio simples", "correlatos", "portal3", "controle de autoridade",
                "artigo destacado", "ver desambiguação", "ver desambiguacao"):
        text = replace_templates(text, {tpl}, lambda n, b: "")
    text = re.sub(r"\{\{Mozart operas[^}]*\}\}", "", text)
    text = re.sub(r"\{\{Wolfgang Amadeus Mozart[^}]*\}\}", "", text)
    text = re.sub(r"\{\{DEFAULTSORT:[^}]*\}\}", "", text)

    # File namespace, gallery namespace and Portuguese file options.
    text = re.sub(r"(?m)^Ficheiro:", "File:", text)
    text = text.replace("[[Ficheiro:", "[[File:").replace("[[Imagem:", "[[File:")

    def file_fix(m: re.Match[str]) -> str:
        args = m.group(1).split("|")
        fixed = []
        for arg in args:
            a = arg.strip()
            mapping_opt = {
                "miniaturadaimagem": "thumb", "direita": "right", "esquerda": "left",
                "centro": "center", "centrar": "center",
            }
            fixed.append(mapping_opt.get(a.lower(), arg))
        return "[[File:" + "|".join(fixed) + "]]"

    text = re.sub(r"\[\[(?:File|Sary):([^\[\]]*)\]\]", file_fix, text, flags=re.I)
    for pt_opt, mg_opt in (
        ("miniaturadaimagem", "thumb"), ("direita", "right"),
        ("esquerda", "left"), ("centro", "center"), ("centrar", "center"),
    ):
        text = text.replace("|" + pt_opt + "|", "|" + mg_opt + "|")
    text = re.sub(r"\[\[scores:([^\]|]+)\|([^\]]+)\]\]",
                  lambda m: f"[https://imslp.org/wiki/{m.group(1)} {m.group(2)}]", text)

    # Drop archive copies, keep labels.
    text = strip_archive_links(text)

    # Leftover unsupported list template outside infobox.
    text = replace_templates(text, {"lista horizontal"}, lambda n, b: horizontal_list("|".join(split_top(b)[1:])))
    return text


def main(job: Path) -> int:
    source = (job / "source.wiki").read_text(encoding="utf-8")
    link_map = json.loads((job / "link-map.json").read_text(encoding="utf-8"))["mappings"]
    mapping = {}
    for key, row in link_map.items():
        if row.get("mg"):
            mapping[key] = row["mg"]
    out = run(source, mapping)
    (job / "source-adapted.wiki").write_text(out, encoding="utf-8")
    print(f"wrote source-adapted.wiki ({len(out)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
