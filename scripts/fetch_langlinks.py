"""Fetch read-only en->mg langlinks for a list of source titles and cache raw batches.

Usage: python3 scripts/fetch_langlinks.py JOB TITLES_FILE
Writes job-relative evidence/langlinks-batch-NN.json (raw formatversion=2 query).
Also writes a human-readable link-map.tsv. No writes to Wikipedia.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from mgwiki_editor.core import Wiki


def main(job: Path, titles_file: Path, language: str = "en") -> int:
    titles = [t.strip() for t in titles_file.read_text(encoding="utf-8").splitlines() if t.strip()]
    titles = list(dict.fromkeys(titles))
    ev = job / "evidence"
    ev.mkdir(exist_ok=True)
    site = Wiki().site(language)
    mapping: dict[str, str | None] = {}
    n = 0
    for i in range(0, len(titles), 50):
        batch = titles[i : i + 50]
        data = site.simple_request(
            action="query",
            titles="|".join(batch),
            prop="langlinks",
            lllang="mg",
            lllimit="max",
            redirects=1,
            formatversion=2,
        ).submit()
        if any(k in data for k in ("continue", "error", "errors", "warnings")):
            print("WARN: unexpected keys in batch", i, list(data.keys()))
        n += 1
        out = ev / f"langlinks-batch-{n:02d}.json"
        out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        # record mapping using resolved titles where possible
        resolved = {}
        for r in data.get("query", {}).get("redirects", []) or []:
            resolved[r.get("from")] = r.get("to")
        for page in data.get("query", {}).get("pages", []):
            title = page.get("title")
            if not title:
                continue
            tgt = None
            for link in page.get("langlinks", []) or []:
                if link.get("lang") == "mg":
                    tgt = link.get("title")
            mapping[title] = tgt
            # also map the originally requested form through redirect
        for src, dst in resolved.items():
            if src not in mapping and dst in mapping:
                mapping[src] = mapping[dst]
    lines = ["# source_title\tmg_title"]
    for k in sorted(mapping, key=str.lower):
        lines.append(f"{k}\t{mapping[k] or ''}")
    (job / "link-map.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"batches={n} titles={len(titles)} mapped={sum(1 for v in mapping.values() if v)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "en"))
