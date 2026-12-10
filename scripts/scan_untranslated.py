"""Report prose text nodes that still look English (heuristic, review-only)."""
from __future__ import annotations
import re, sys
from pathlib import Path
import mwparserfromhell as mw

STOP = {"the","of","and","is","are","was","were","with","this","that","by","from",
        "which","for","as","in","to","on","an","it","its","or","be","has","have",
        "not","but","their","these","such","can","one","two","when","where","who",
        "also","between","through","into","than","more","most","other","all","some"}
TECH = {"structure","structures","equation","equations","ring","rings","field","fields",
        "group","groups","integer","integers","addition","subtraction","multiplication",
        "division","algebra","arithmetic","variable","matrix","vector","space","set",
        "sets","function","polynomial","coefficient","degree","theorem","proof","number",
        "numbers","graph","line","plane","solution","solutions","value","values","term",
        "terms","operation","operations","element","elements","property","properties"}

def text_nodes(code, out):
    for node in code.nodes:
        if isinstance(node, mw.nodes.Text):
            out.append(str(node))
        elif isinstance(node, mw.nodes.Tag) and str(node.tag).strip().casefold() in {"ref","math","references"}:
            continue
        elif isinstance(node, mw.nodes.Template):
            continue
        elif isinstance(node, mw.nodes.Wikilink):
            if str(node.title).strip().casefold().startswith(("file:","sary:","image:","category:","sokajy:")):
                if node.text is not None:
                    text_nodes(mw.parse(str(node.text)), out)
                continue
            if node.text is not None:
                text_nodes(mw.parse(str(node.text)), out)
        elif isinstance(node, mw.nodes.ExternalLink):
            if node.title is not None:
                text_nodes(mw.parse(str(node.title)), out)
        elif isinstance(node, mw.nodes.Heading):
            text_nodes(node.title, out)
        else:
            try:
                text_nodes(node, out)
            except Exception:
                pass

def main(*paths: Path) -> int:
    for p in paths:
        raw = p.read_text(encoding="utf-8")
        code = mw.parse(raw)
        nodes: list[str] = []
        text_nodes(code, nodes)
        hits = 0
        print("###", p)
        for text in nodes:
            words = re.findall(r"[A-Za-z][A-Za-z'-]+", text)
            low = [w.lower() for w in words]
            s = sum(1 for w in low if w in STOP)
            t = sum(1 for w in low if w in TECH)
            if s + t >= 3:
                hits += 1
                print("   ", repr(text.strip()[:220]))
        if not hits:
            print("    (none)")
    return 0

if __name__ == "__main__":
    sys.exit(main(*[Path(a) for a in sys.argv[1:]]))
