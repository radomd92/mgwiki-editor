"""Lowercase Malagasy link labels after 'ny' and drop English plural -s after links."""
from __future__ import annotations
import re, sys
from pathlib import Path

NAMES = {
    "Al-Khwarizmi", "Alfred North Whitehead", "Bhāskara II", "Brahmagupta",
    "Carl Friedrich Gauss", "David Hilbert", "Diophante d'Alexandrie",
    "Emmy Noether", "Évariste Galois", "Gerolamo Cardano", "Niels Henrik Abel",
    "Omar Khayyám", "Pitagôra", "René Descartes", "Emil Artin", "Ernst Steinitz",
    "Fibonacci", "François Viète", "Garrett Birkhoff", "Paolo Ruffini",
    "Qin Jiushao", "Thābit ibn Qurra", "Babilônia", "Ejipta", "Gresy", "Sina",
    "India", "Andro Taloha", "Grisia Taloha", "Ejipta tamin' ny Andro Taloha",
    "Al-Jabr", "Arithmetica", "Liber Abaci", "Mathematical Treatise in Nine Sections",
}
SKIP = {"see-also", "sources", "notes-citations", "external-links"}
PLURAL = re.compile(r"\]\]s(?![^\W\d_])", re.UNICODE)
AFTER_NY = re.compile(r"(\b[Nn]y\s+\[\[([^\]|]+)\|)([A-Z])([^\]|]*\]\])", re.UNICODE)


def main(job: Path) -> int:
    report = []
    for path in sorted(job.glob("sections/*/section.wiki")):
        if path.parent.name in SKIP:
            continue
        text = path.read_text(encoding="utf-8")
        plural = len(PLURAL.findall(text))
        text = PLURAL.sub("]]", text)

        def fix(m: re.Match[str]) -> str:
            target = m.group(2).strip()
            if target in NAMES or target in NAMES or target.split("|")[0] in NAMES:
                return m.group(0)
            return m.group(1) + m.group(3).lower() + m.group(4)

        new, changed = AFTER_NY.subn(fix, text)
        if new != text:
            path.write_text(new, encoding="utf-8")
        report.append({"section": path.parent.name, "plural_s_removed": plural,
                       "labels_lowercased": changed})
    print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
