"""Restore named-reference definitions that the note flattening removed.

Some English notes (`{{efn|...}}`) contained the only `<ref name="X">citation</ref>`
definition for a name also called in prose. The adapter turns a note into a group
ref and cannot nest refs, so the definition text was flattened into the note and
the prose call `<ref name="X"/>` became undefined. This script rebuilds the exact
converted citation text from the pinned source and inserts it at the first call
site, in section-plan order. Deterministic, offline, no prose change.

Usage: python3 scripts/fix_undefined_named_refs.py JOB
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import adapt_source as A  # noqa: E402

OPEN = re.compile(r"<ref\b([^>]*?)(?<!/)>", re.S)
SELF = re.compile(r"<ref\b([^>]*?)/>", re.S)


def ref_name(attr: str) -> str | None:
    match = re.search(r'name="([^"]+)"', attr)
    return match.group(1).strip() if match else None


def definitions(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for m in OPEN.finditer(text):
        name = ref_name(m.group(1))
        if not name:
            continue
        end = text.find("</ref>", m.end())
        if end < 0:
            continue
        content = text[m.end() : end]
        if "<ref" in content:
            continue
        out.setdefault(name, content)
    return out


def main(job: Path) -> int:
    plan = json.loads((job / "section-plan.json").read_text(encoding="utf-8"))
    dirs = [job / row["directory"] for row in plan]
    files = [d / "section.wiki" for d in dirs]
    texts = {p: p.read_text(encoding="utf-8") for p in files if p.is_file()}

    defined = set()
    called = set()
    for text in texts.values():
        defined |= set(definitions(text))
        called |= {ref_name(m.group(1)) for m in SELF.finditer(text) if ref_name(m.group(1))}

    source = (job / "source.wiki").read_text(encoding="utf-8")
    source_defs = definitions(source)
    missing = sorted(n for n in called - defined if n in source_defs)
    report = []
    for name in missing:
        converted = A.run(source_defs[name])
        if converted.startswith("<ref>"):
            definition = converted.replace("<ref>", f'<ref name="{name}">', 1)
        else:
            definition = f'<ref name="{name}">{converted}</ref>'
        call = f'<ref name="{name}"/>'
        for path in files:
            if path not in texts:
                continue
            text = texts[path]
            if call in text:
                texts[path] = text.replace(call, definition, 1)
                report.append({"name": name, "section": path.parent.name, "bytes": len(definition)})
                break
        else:
            report.append({"name": name, "section": None, "bytes": 0})
    for path, text in texts.items():
        path.write_text(text, encoding="utf-8")
    (job / "named-ref-fix.json").write_text(
        json.dumps({"schema": 1, "fixed": report}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
