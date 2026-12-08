#!/usr/bin/env python3
"""Batch-read en->mg langlinks for a job's link inventory; evidence only.

Saves incrementally so a later failure never loses completed batches.
"""

import json
import sys
from pathlib import Path

from mgwiki_editor.core import GuardError, Wiki


def main(job: str, targets_path: str, out_path: str, start_at: int = 0) -> int:
    targets = json.loads(Path(targets_path).read_text(encoding="utf-8"))
    titles = [t for t, _labels in targets]
    out = Path(out_path)
    if out.exists():
        result = json.loads(out.read_text(encoding="utf-8"))
    else:
        result = {"schema": 1, "language": "en", "target_lang": "mg", "batches": []}
    done = {b["start"] for b in result["batches"]}
    wiki = Wiki()
    for start in range(start_at, len(titles), 50):
        if start in done:
            continue
        batch = titles[start : start + 50]
        try:
            data = wiki.link_targets("en", batch)
        except GuardError as exc:
            # One bad title poisons the batch: fall back to singles, keeping order.
            print(json.dumps({"batch": start, "error": str(exc)}), flush=True)
            mapped = {}
            for one in batch:
                try:
                    data = wiki.link_targets("en", [one])
                except GuardError as single_exc:
                    mapped[one] = {"error": str(single_exc)}
                    continue
                pages = data["response"].get("query", {}).get("pages", [])
                for page in pages:
                    mapped[one] = [
                        link.get("title")
                        for link in page.get("langlinks", [])
                        if link.get("lang") == "mg"
                    ]
            result["batches"].append({"start": start, "requested": batch, "map": mapped})
            out.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
            continue
        pages = data["response"].get("query", {}).get("pages", [])
        mapped = {}
        for page in pages:
            mapped[page.get("title", "")] = [
                link.get("title")
                for link in page.get("langlinks", [])
                if link.get("lang") == "mg"
            ]
        result["batches"].append({"start": start, "requested": batch, "map": mapped})
        out.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        print(json.dumps({"batch": start, "pages": len(pages)}), flush=True)
    return 0


if __name__ == "__main__":
    args = sys.argv[1:]
    sys.exit(main(args[0], args[1], args[2], int(args[3]) if len(args) > 3 else 0))
