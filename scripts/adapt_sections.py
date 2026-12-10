"""Write mgwiki-adapted per-section source fragments for section workers.

For every planned section, apply the same markup adaptation used for the whole
article (scripts/adapt_source.py) to that section's pinned source.wiki fragment,
producing sections/<id>/source-mgwiki.wiki. Read-only over pinned inputs; the
fragment is an extra coordinator-supplied working source, not a pinned artifact.

Usage: python3 scripts/adapt_sections.py JOB
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adapt_source import run  # noqa: E402


def main(job: Path) -> int:
    plan = json.loads((job / "section-plan.json").read_text(encoding="utf-8"))
    pieces = []
    for row in plan:
        directory = job / row["directory"]
        raw = (directory / "source.wiki").read_text(encoding="utf-8")
        adapted = run(raw)
        (directory / "source-mgwiki.wiki").write_text(adapted, encoding="utf-8")
        pieces.append(adapted)
        print(f"{row['id']}: {len(raw)} -> {len(adapted)} bytes")
    whole = run((job / "source.wiki").read_text(encoding="utf-8"))
    concat = "".join(pieces)
    print(f"whole={len(whole)} concat={len(concat)} equal={whole == concat}")
    if whole != concat:
        # Report the first divergence for review; never silently accept it.
        for i, (a, b) in enumerate(zip(whole, concat)):
            if a != b:
                print(f"first divergence at byte {i}: whole={whole[max(0,i-60):i+60]!r}")
                break
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
