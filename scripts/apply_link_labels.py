"""Add Malagasy display labels to bare English wikilinks in section files.

Bare `[[English target]]` links would surface as English plain text after the
assembly link mapping (unmapped targets become their label). This pass supplies
a reviewed Malagasy label from, in order: the manual label table, the verified
en->mg link map, or the term memo. Labels equal to the target are skipped.
See-also and sources sections are left untouched.

Usage: python3 scripts/apply_link_labels.py JOB
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

BARE = re.compile(r"\[\[([^\[\]|:#]+)\]\]")
SKIP_SECTIONS = {"see-also", "sources", "notes-citations", "external-links"}


def load_tsv(path: Path) -> dict[str, str]:
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or "\t" not in line:
            continue
        src, _, dst = line.partition("\t")
        out[src.strip()] = dst.strip()
    return out


def main(job: Path) -> int:
    manual = load_tsv(job / "manual-link-labels.tsv")
    link_map = json.loads((job / "link-map.json").read_text(encoding="utf-8"))["mappings"]
    mapped = {}
    for key, row in link_map.items():
        if row.get("mg"):
            mapped[key.lower()] = row["mg"]
    memo = {}
    for record in json.loads((job / "vocabulary.json").read_text(encoding="utf-8")):
        term = record["source_term"].lower()
        memo[term] = record["chosen_expression"]
        if not term.endswith("s"):
            memo[term + "s"] = record["chosen_expression"]

    unresolved: dict[str, int] = {}
    report = []
    for path in sorted(job.glob("sections/*/section.wiki")):
        if path.parent.name in SKIP_SECTIONS:
            continue
        text = path.read_text(encoding="utf-8")
        changed = 0

        def repl(m: re.Match[str]) -> str:
            nonlocal changed
            target = m.group(1).strip()
            low = target.lower()
            if low.startswith(("file:", "sary:", "image:")):
                return m.group(0)
            label = manual.get(target)
            if label is None:
                label = mapped.get(target.replace("_", " ").lower())
            if label is None:
                label = memo.get(low)
            if label is None:
                if target[:1].islower():
                    unresolved[target] = unresolved.get(target, 0) + 1
                return m.group(0)
            if label == target:
                return m.group(0)
            changed += 1
            return f"[[{target}|{label}]]"

        new = BARE.sub(repl, text)
        path.write_text(new, encoding="utf-8")
        report.append({"section": path.parent.name, "labelled": changed})
    (job / "link-label-report.json").write_text(
        json.dumps({"schema": 1, "sections": report, "unresolved": unresolved},
                   ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({"sections": report, "unresolved_count": len(unresolved),
                      "unresolved": unresolved}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
