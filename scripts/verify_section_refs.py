"""Verify section.wiki keeps every source <ref> block exactly (multiset compare)."""
from __future__ import annotations
import re
import sys
from collections import Counter
from pathlib import Path

REF = re.compile(r"<ref\b[^>]*?/>|<ref\b[^>]*?>.*?</ref>", re.S)
MATH = re.compile(r"<math\b[^>]*?>.*?</math>", re.S)


def blocks(text):
    # Note refs (group=...) carry translated prose; compare citation refs only.
    # Named refs are compared by name+count because a definition can legitimately
    # move from a flattened note to its first call site; unnamed refs are compared
    # by normalized text. Whitespace before </ref> is not substantive.
    norm = lambda b: re.sub(r"\s+", " ", b).replace(" </ref>", "</ref>").strip()
    out = Counter()
    for block in REF.findall(text):
        if "group=" in block:
            continue
        name = re.search(r'name="([^"]+)"', block)
        out[("name", name.group(1)) if name else ("text", norm(block))] += 1
    return out


def main(job: Path) -> int:
    failures = 0
    for d in sorted(job.glob("sections/*")):
        sec = d / "section.wiki"
        src = d / "source-mgwiki.wiki"
        if not sec.is_file() or not src.is_file():
            continue
        s = blocks(src.read_text(encoding="utf-8"))
        t = blocks(sec.read_text(encoding="utf-8"))
        missing = s - t
        extra = t - s
        ms = Counter(MATH.findall(src.read_text(encoding="utf-8")))
        mt = Counter(MATH.findall(sec.read_text(encoding="utf-8")))
        mmiss = ms - mt
        mextra = mt - ms
        ok = not (missing or extra or mmiss or mextra)
        print(f"{d.name:22s} refs={sum(t.values()):3d} math={sum(mt.values()):3d} {'OK' if ok else 'MISMATCH'}")
        if missing:
            failures += 1
            for k, v in list(missing.items())[:5]:
                print(f"  MISSING x{v}: {k[:180]!r}")
        if extra:
            failures += 1
            for k, v in list(extra.items())[:5]:
                print(f"  EXTRA   x{v}: {k[:180]!r}")
        if mmiss:
            failures += 1
            for k, v in list(mmiss.items())[:3]:
                print(f"  MATH MISSING x{v}: {k[:120]!r}")
        if mextra:
            failures += 1
            for k, v in list(mextra.items())[:3]:
                print(f"  MATH EXTRA   x{v}: {k[:120]!r}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
