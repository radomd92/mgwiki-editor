"""Normalize worker vocabulary evidence paths to safe section-relative paths."""
from __future__ import annotations
import json, os, sys
from pathlib import Path

def main(job: Path) -> int:
    report = []
    for path in sorted(job.glob("sections/*/vocabulary.json")):
        section = path.parent
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = data.get("terms", data.get("entries", []))
        kept, dropped = 0, []
        for record in data:
            files = record.get("evidence_files", [])
            if not isinstance(files, list):
                files = []
            new = []
            for name in files:
                if not isinstance(name, str):
                    dropped.append(str(name))
                    continue
                candidate = (section / name).resolve()
                if candidate.is_file() and candidate.is_relative_to(job.resolve()):
                    new.append(Path(os.path.relpath(candidate, section.resolve())).as_posix())
                    kept += 1
                    continue
                candidate = (job / name).resolve()
                if candidate.is_file() and candidate.is_relative_to(job.resolve()):
                    new.append(Path(os.path.relpath(candidate, section.resolve())).as_posix())
                    kept += 1
                    continue
                dropped.append(name)
            record["evidence_files"] = sorted(set(new))
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        report.append({"section": section.name, "records": len(data), "kept": kept,
                       "dropped": sorted(set(dropped))})
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
