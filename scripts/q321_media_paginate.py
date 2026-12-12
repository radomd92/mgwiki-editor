"""Pin complete guarded mgwiki file metadata API continuation, then inspect offline."""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mgwiki_editor.core import Wiki
from mgwiki_editor.licenses import license_evidence

os.environ.setdefault("PYTHONUTF8", "1")
job = Path("runs/backlog-q321-milky-way-20261212-a1")
directory = job / "evidence/media-metadata-v1"
names = [x["filename"] for x in json.loads((job / "evidence/offline-audit-v5-metadata-audit.json").read_text(encoding="utf-8"))["files"]]
wiki = Wiki()
site = wiki.site("mg")
for index, filename in enumerate(names):
    out = directory / f"file-{index:02}.json"
    if out.exists():
        continue
    pages = []
    first = directory / f"file-{index:02}-raw-response.json"
    if first.exists():
        data = json.loads(first.read_text(encoding="utf-8"))
    else:
        data = wiki.file_metadata(filename)
        first.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for batch in range(20):
        if any(x in data for x in ("error", "errors", "warnings")):
            raise RuntimeError(f"API error at {filename}: inspect raw response")
        rows = data.get("query", {}).get("pages", [])
        if len(rows) != 1 or rows[0].get("ns") != 6:
            raise RuntimeError(f"unexpected file identity at {filename}: inspect raw response")
        pages.append(rows[0])
        token = data.get("continue")
        if not token:
            break
        data = site.simple_request(action="query", titles="File:" + filename, prop="imageinfo", iiprop="url|timestamp|sha1|extmetadata", formatversion=2, **token).submit()
        (directory / f"file-{index:02}-continuation-{batch + 1:02}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    else:
        raise RuntimeError(f"over 20 pages of file versions: {filename}; retain work")
    main = dict(pages[0])
    main["imageinfo"] = [info for page in pages for info in page.get("imageinfo", [])]
    result = license_evidence(filename, {"query": {"pages": [main]}})
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{index:02} {filename}: {len(pages)} complete API pages, {len(main['imageinfo'])} file versions", flush=True)
(directory / "filename-index.json").write_text(json.dumps(names, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
