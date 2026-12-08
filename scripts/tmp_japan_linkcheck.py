"""Offline: list internal link targets in a draft and classify them vs allow-list."""
import json
import re
import sys
from pathlib import Path

JOB = Path("runs/japan-en-20261208")


def main(draft_path: str) -> int:
    text = Path(draft_path).read_text(encoding="utf-8")
    allow = json.load(open(JOB / "evidence/link-decisions.json", encoding="utf-8"))
    verified = set(allow["verified_from_langlinks"].values()) | set(
        allow["verified_manual"].values()
    )
    targets = []
    for m in re.finditer(r"\[\[([^|\]#]+)(?:[|#][^\]]*)?\]\]", text):
        t = m.group(1).strip()
        if re.match(r"(File|Sary|Category|Sokajy|Arkivo|Endrika|Template):", t, re.I):
            continue
        targets.append(t)
    seen = {}
    for t in targets:
        seen[t] = seen.get(t, 0) + 1
    bad = {t: n for t, n in seen.items() if t not in verified}
    print("unique", len(seen), "occurrences", len(targets), "not_in_allowlist", len(bad))
    for t, n in sorted(bad.items()):
        print("CHECK", n, t)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
