"""Conservative offline archive cleanup for assembled citation candidates."""

import re

import mwparserfromhell as mw

from .core import ARCHIVE_URL, GuardError
from .packets import CITATIONS, LITERAL_TAGS

WRAPPER = re.compile(
    r"(?:https?:)?//(?:web\.archive\.org/web/|archive\.(?:today|is|ph)/)"
    r"\d{8,14}(?:[a-z]+_)?/(https?://[^\s<>\[\]{}|]+)$",
    re.I,
)


def _original(url):
    match = WRAPPER.fullmatch(url)
    return match[1] if match and not ARCHIVE_URL.search(match[1]) else ""


def clean_citation_archives(text: str) -> tuple[str, list[dict]]:
    """Preserve original targets, page labels, metadata, notes and access dates."""
    doc = mw.parse(text)
    changes = []

    def citation(t):
        params = {}
        for param in t.params:
            key = re.sub(r"[-_ ]", "", str(param.name).strip().lower())
            if key in {"archiveurl", "archivedate", "url", "urlaccess", "urlstatus"}:
                if key in params:
                    raise GuardError(f"Ambiguous citation field: {key}")
                params[key] = param
        old = str(t)
        url = str(params["url"].value).strip() if "url" in params else ""
        archive = str(params["archiveurl"].value).strip() if "archiveurl" in params else ""
        if archive and not ARCHIVE_URL.match(archive):
            raise GuardError("Non-archive target in archive field; review original URL.")
        if ARCHIVE_URL.match(url) or (not url and archive):
            dest = _original(url) or _original(archive)
            if dest:
                t.add("url", dest, preserve_spacing=False)
            elif "url" in params:
                t.remove(params["url"])
            for key in ("urlaccess", "urlstatus"):
                if key in params:
                    t.remove(params[key])
        for key in ("archiveurl", "archivedate"):
            if key in params:
                t.remove(params[key])
        if old != str(t):
            changes.append({"before": old, "after": str(t)})

    def visit(code):
        for node in list(code.nodes):
            if isinstance(node, mw.nodes.Tag) and str(node.tag).lower() in LITERAL_TAGS:
                continue
            if isinstance(node, mw.nodes.Template):
                name = str(node.name).replace("_", " ").strip().casefold()
                if name in CITATIONS or name.startswith("cite "):
                    citation(node)
                    for param in node.params:
                        if str(param.name).strip().lower() in {"page", "pages", "p", "pp"}:
                            visit(param.value)
                continue
            if isinstance(node, mw.nodes.ExternalLink) and ARCHIVE_URL.match(str(node.url)):
                original = _original(str(node.url))
                old = str(node)
                if original:
                    node.url = original
                    replacement = str(node)
                elif node.title and str(node.title).strip():
                    replacement = str(node.title)
                    code.replace(node, replacement, recursive=False)
                else:
                    raise GuardError("Archive-only bare link; review before removing evidence.")
                changes.append({"before": old, "after": replacement})
            elif isinstance(node, mw.nodes.Tag):
                visit(node.contents)

    visit(doc)
    return str(doc), changes
