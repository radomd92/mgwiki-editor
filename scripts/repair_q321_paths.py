"""Normalize Q321 section evidence paths after worker handoffs; no network."""

import hashlib
import json
import sys
from pathlib import Path

job = Path("runs/backlog-q321-milky-way-20261212-a1").resolve()
if "--restore-section-relative" in sys.argv:
    history = json.loads((job / "evidence" / "section-vocabulary-path-repair-v2.json").read_text(encoding="utf-8"))
    for row in history:
        path = job / "sections" / row["section"] / "vocabulary.json"
        records = json.loads(path.read_text(encoding="utf-8"))
        for edit in row["edits"]:
            record = records[edit["record"]]
            candidate = (path.parent / edit["from"]).resolve()
            if candidate != (job / edit["to"]).resolve() or not candidate.is_file():
                raise ValueError(f"not same worker evidence: {path} {edit}")
            files = record["evidence_files"]
            try:
                files[files.index(edit["to"])] = edit["from"]
            except ValueError:
                raise ValueError(f"changed worker record: {path} {edit}") from None
        path.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("restored section-relative paths, retaining mistaken v2 report for history")
    sys.exit(0)
log = []
for path in sorted((job / "sections").glob("*/vocabulary.json")):
    raw = path.read_bytes()
    records = json.loads(raw)
    edits = []
    for number, record in enumerate(records):
        for index, value in enumerate(record.get("evidence_files", [])):
            if (job / value).is_file():
                continue
            candidate = (path.parent / value).resolve()
            if not candidate.is_file() or not candidate.is_relative_to(job):
                raise ValueError(f"missing evidence: {path} record {number}: {value}")
            corrected = candidate.relative_to(job).as_posix()
            record["evidence_files"][index] = corrected
            edits.append({"record": number, "from": value, "to": corrected})
    if edits:
        path.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log.append({"section": path.parent.name, "before_sha256": hashlib.sha256(raw).hexdigest(), "after_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "edits": edits})
destination = job / "evidence" / "section-vocabulary-path-repair-v2.json"
if destination.exists():
    raise ValueError(f"output exists: {destination}")
destination.write_text(json.dumps(log, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(f"normalized {sum(len(row['edits']) for row in log)} paths: {destination}")
