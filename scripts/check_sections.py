#!/usr/bin/env python3
"""Offline section fragment checks for a translation job (report only)."""

import json
import re
import sys
from pathlib import Path

ARCHIVE = re.compile(r"archive\.(?:org|today|is|fo|ph|li|md|vn)|web\.archive|ghostarchive", re.I)
FOREIGN_TEMPLATE = re.compile(
    r"\{\{\s*(?:Main|Main article|See also|Further|Details|About|Distinguish|Short description|"
    r"Use dmy dates|Use Australian English|Cite web|Cite book|Cite journal|Cite news|Cite report|"
    r"Harvnb|Cvt|Convert|As of|Portal|Clear|Reflist|Refbegin|Refend|Sister project links|"
    r"Columns-list|Multiple image|Switcher|Legend|Center|Current leader|COVID-19 data)\b",
    re.I,
)
MD = re.compile(r"(^|\n)\s*(#+\s|\*\*\*|\[[^\]]+\]\([^)]+\)|```)", re.I)


def main(job: str) -> int:
    job_dir = Path(job).resolve()
    plan = json.loads((job_dir / "section-plan.json").read_text(encoding="utf-8"))
    defs: dict[str, list[str]] = {}
    uses: dict[str, list[str]] = {}
    for row in plan:
        path = job_dir / row["directory"] / "section.wiki"
        if not path.is_file():
            print(f"{row['id']}: MISSING section.wiki")
            continue
        text = path.read_text(encoding="utf-8")
        heads = [
            f"{len(m.group(1))}:{m.group(2).strip()}"
            for m in re.finditer(r"(?m)^(={2,6})\s*(.*?)\s*\1\s*$", text)
        ]
        named_defs = re.findall(r'<ref\s+name\s*=\s*"([^"]+)"\s*>', text)
        for name in named_defs:
            defs.setdefault(name, []).append(row["id"])
        named_uses = re.findall(r'<ref\s+name\s*=\s*"([^"]+)"\s*/>', text)
        for name in named_uses:
            uses.setdefault(name, []).append(row["id"])
        archives = len(ARCHIVE.findall(text))
        foreign = sorted({m.group(1) for m in FOREIGN_TEMPLATE.finditer(text)})
        md = [m.group(0).strip() for m in MD.finditer(text)]
        print(
            f"{row['id']}: {len(text)}B heads={heads} refs={text.count('<ref')} "
            f"named_defs={len(named_defs)} archive={archives} foreign_templates={foreign} md={md[:3]}"
        )
    problems = []
    for name, sections in defs.items():
        if len(sections) > 1:
            problems.append(f"duplicate definition {name!r} in {sections}")
    for name, sections in uses.items():
        if name not in defs:
            problems.append(f"reuse without definition {name!r} in {sections}")
    print("\nREF PROBLEMS:" if problems else "\nNO ref-name problems")
    for item in problems:
        print(" -", item)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
