"""Write per-section adapted sources for the Portuguese->Malagasy Mozart job."""
from __future__ import annotations
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from adapt_pt_source import run  # noqa: E402


def main(job: Path) -> int:
    plan = json.loads((job / "section-plan.json").read_text(encoding="utf-8"))
    link_map = json.loads((job / "link-map.json").read_text(encoding="utf-8"))["mappings"]
    mapping = {k: v["mg"] for k, v in link_map.items() if v.get("mg")}
    pieces = []
    for row in plan:
        directory = job / row["directory"]
        raw = (directory / "source.wiki").read_text(encoding="utf-8")
        adapted = run(raw, mapping)
        (directory / "source-mgwiki.wiki").write_text(adapted, encoding="utf-8")
        pieces.append(adapted)
        print(f"{row['id']}: {len(raw)} -> {len(adapted)} bytes")
    whole = run((job / "source.wiki").read_text(encoding="utf-8"), mapping)
    concat = "".join(pieces)
    print(f"whole={len(whole)} concat={len(concat)} equal={whole == concat}")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
