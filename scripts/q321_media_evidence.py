"""Serial guarded CLI metadata reads for Q321 draft filenames; no resource downloads."""

import json
import os
import subprocess
import sys
from pathlib import Path

job = Path("runs/backlog-q321-milky-way-20261212-a1")
report = json.loads((job / "evidence/offline-audit-v5-metadata-audit.json").read_text(encoding="utf-8"))
directory = job / "evidence/media-metadata-v1"
directory.mkdir(exist_ok=True)
names = [item["filename"] for item in report["files"]]
assert len(names) == len(set(names))
for index, filename in enumerate(names):
    output = directory / f"file-{index:02}.json"
    if output.exists():
        continue
    cmd = [sys.executable, "-m", "mgwiki_editor", "license-evidence", "--filename", filename, "--output", str(output), "--summary"]
    env = dict(os.environ, PYTHONUTF8="1", LC_ALL="C.UTF-8")
    result = subprocess.run(cmd, env=env, text=True, capture_output=True)
    print(f"{index:02} {filename}: exit={result.returncode} {result.stdout[:300]} {result.stderr[:450]}", flush=True)
    if result.returncode:
        raise SystemExit(f"Stopped on first error at {index}: {filename}; no retry")
(directory / "filename-index.json").write_text(json.dumps(names, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
