"""Batch read-only mg langlinks + file metadata for the Japan job; evidence only."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mgwiki_editor.core import Wiki

JOB = Path("runs/japan-en-20261208")


def batches(items, size=50):
    for i in range(0, len(items), size):
        yield items[i : i + size]


def main() -> int:
    wiki = Wiki()
    site = wiki.site("en")
    links = json.load(open("/tmp/opencode/japan-links.json", encoding="utf-8"))
    out = {}
    for batch in batches(links):
        data = site.simple_request(
            action="query",
            titles="|".join(batch),
            prop="langlinks",
            lllang="mg",
            lllimit="max",
            redirects="1",
            formatversion=2,
        ).submit()
        q = data.get("query", {})
        out["batches"] = out.get("batches", [])
        out["batches"].append(q)
    (JOB / "evidence").mkdir(parents=True, exist_ok=True)
    (JOB / "evidence" / "link-map-raw.json").write_text(
        json.dumps(out, ensure_ascii=False), encoding="utf-8"
    )

    files = json.load(open("/tmp/opencode/japan-files.json", encoding="utf-8"))
    mgsite = wiki.site("mg")
    fdata = mgsite.simple_request(
        action="query",
        titles="|".join("File:" + f for f in files),
        prop="imageinfo",
        iiprop="url|mime|size|extmetadata",
        formatversion=2,
    ).submit()
    (JOB / "evidence" / "files-mgwiki-raw.json").write_text(
        json.dumps(fdata, ensure_ascii=False), encoding="utf-8"
    )
    print("ok", len(links), len(files))
    return 0


if __name__ == "__main__":
    sys.exit(main())
