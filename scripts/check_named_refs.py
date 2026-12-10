"""Report named-reference calls without a definition across a draft/fragment set."""
from __future__ import annotations
import re, sys
from pathlib import Path

OPEN = re.compile(r"<ref\b([^>]*?)(?<!/)>", re.S)
SELF = re.compile(r"<ref\b([^>]*?)/>", re.S)


def names(attr: str):
    m = re.search(r'name="([^"]+)"', attr)
    return m.group(1).strip() if m else None


def scan(text: str):
    defs = set()
    calls = set()
    for m in OPEN.finditer(text):
        n = names(m.group(1))
        if n:
            defs.add(n)
    for m in SELF.finditer(text):
        n = names(m.group(1))
        if n:
            calls.add(n)
    return defs, calls


def main(*paths: Path) -> int:
    defs, calls = set(), set()
    for p in paths:
        d, c = scan(p.read_text(encoding="utf-8"))
        defs |= d
        calls |= c
    missing = calls - defs
    print(f"definitions={len(defs)} calls={len(calls)} undefined={len(missing)}")
    for n in sorted(missing):
        print("  UNDEFINED:", n)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main(*[Path(a) for a in sys.argv[1:]]))
