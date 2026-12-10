"""Normalize Malagasy link-label capitalization inside section files.

Sentences start with a capital; mid-sentence labels are lowercase except for
protected proper names, places and work titles. Labels are only changed on their
first letter. Does not touch See also, sources or note files.
"""
from __future__ import annotations
import json, re, sys
from pathlib import Path
import mwparserfromhell as mw

NAMES = {
    "Al-Khwarizmi", "Alfred North Whitehead", "Bhāskara II", "Brahmagupta",
    "Carl Friedrich Gauss", "David Hilbert", "Diophante d'Alexandrie",
    "Emmy Noether", "Évariste Galois", "Gerolamo Cardano", "Niels Henrik Abel",
    "Omar Khayyám", "Pitagôra", "René Descartes", "Emil Artin", "Ernst Steinitz",
    "Fibonacci", "François Viète", "Garrett Birkhoff", "Paolo Ruffini",
    "Qin Jiushao", "Thābit ibn Qurra", "Babilônia", "Ejipta", "Gresy", "Sina",
    "India", "Andro Taloha", "Grisia Taloha", "Ejipta tamin' ny Andro Taloha",
    "Al-Jabr", "Arithmetica", "Liber Abaci", "Mathematical Treatise in Nine Sections",
    "Eoklida", "Elements", "Library of Congress",
}
SKIP = {"see-also", "sources", "notes-citations", "external-links"}


def sentence_start(text: str, pos: int) -> bool:
    i = pos - 1
    while i >= 0 and text[i] in " \t":
        i -= 1
    if i < 0:
        return True
    return text[i] in ".!?:\n"


def main(job: Path) -> int:
    report = []
    for path in sorted(job.glob("sections/*/section.wiki")):
        if path.parent.name in SKIP:
            continue
        text = path.read_text(encoding="utf-8")
        edits = 0
        out = []
        last = 0
        for m in re.finditer(r"\[\[([^\]|]+)\|([^\]]+)\]\]", text):
            label = m.group(2)
            if label.startswith(("''", "[[", "File:", "Sary:")):
                continue
            bare = label.split("|")[0].strip()
            if bare in NAMES or bare.split("'")[0].strip() in NAMES:
                continue
            if not label or not label[0].isalpha():
                continue
            want_upper = sentence_start(text, m.start())
            first = label[0]
            fixed = first.upper() if want_upper else first.lower()
            if fixed != first:
                new_label = fixed + label[1:]
                out.append(text[last : m.start(2)])
                out.append(new_label)
                last = m.end(2)
                edits += 1
        if edits:
            out.append(text[last:])
            path.write_text("".join(out), encoding="utf-8")
        report.append({"section": path.parent.name, "edits": edits})
    print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
