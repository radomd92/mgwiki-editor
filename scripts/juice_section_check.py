"""Deterministic handoff checks for the Juice job sections. Not editorial review."""
from __future__ import annotations

import json
import re
from pathlib import Path

import mwparserfromhell as mw

JOB = Path("runs/juice-en-20261207")
FORBIDDEN = [
    "use dmy dates",
    "short description",
    "about",
    "pp-semi",
    "pp-move",
    "cn",
    "citation needed",
    "more references",
    "unreferenced section",
    "portal-inline",
    "fruit juice",
    "authority control",
]


def names(code) -> list[str]:
    out = []
    for tag in code.filter_tags(matches=lambda t: str(t.tag).strip().casefold() == "ref"):
        attrs = {str(a.name).strip(): str(a.value).strip() for a in tag.attributes}
        if "name" in attrs:
            out.append(attrs["name"])
    return out


def ref_bodies(code) -> list[str]:
    return [
        str(tag).strip()
        for tag in code.filter_tags(matches=lambda t: str(t.tag).strip().casefold() == "ref")
    ]


def images(code) -> list[str]:
    out = []
    for link in code.filter_wikilinks():
        title = str(link.title).strip()
        if title.casefold().startswith(("file:", "image:")):
            out.append(title.split(":", 1)[1].strip())
    return out


def main() -> int:
    plan = json.loads((JOB / "section-plan.json").read_text(encoding="utf-8"))
    report = []
    for row in plan:
        sid = row["id"]
        directory = JOB / row["directory"]
        source = (directory / "source.wiki").read_text(encoding="utf-8")
        section_path = directory / "section.wiki"
        notes_path = directory / "notes.wiki"
        item = {"id": sid, "section_exists": section_path.exists(), "notes_exists": notes_path.exists()}
        if not section_path.exists():
            report.append(item)
            continue
        draft = section_path.read_text(encoding="utf-8")
        scode = mw.parse(source)
        dcode = mw.parse(draft)
        item["source_refs"] = len(names(scode))
        item["draft_refs"] = len(names(dcode))
        item["source_ref_names"] = names(scode)
        item["draft_ref_names"] = names(dcode)
        item["ref_names_match"] = names(scode) == names(dcode)
        item["ref_bodies_match"] = ref_bodies(scode) == ref_bodies(dcode)
        if not item["ref_bodies_match"]:
            src_bodies = ref_bodies(scode)
            dst_bodies = ref_bodies(dcode)
            item["ref_body_diff_index"] = next(
                (
                    i
                    for i, (a, b) in enumerate(zip(src_bodies, dst_bodies), 1)
                    if a != b
                ),
                None,
            )
        item["source_images"] = images(scode)
        item["draft_images"] = images(dcode)
        item["images_match"] = images(scode) == images(dcode)
        item["forbidden_templates"] = [
            name
            for name in FORBIDDEN
            if re.search(r"\{\{\s*" + re.escape(name) + r"\b", draft, flags=re.IGNORECASE)
        ]
        item["markdown_fence"] = "```" in draft
        item["markdown_link"] = bool(re.search(r"\[[^\]]+\]\([^)]+\)", draft))
        item["markdown_bold"] = "**" in draft
        item["bad_apostrophe"] = re.findall(
            r"\b(?:amin|tamin|an|ho\s+an|izay|noho|rehefa)'[A-Za-zÀ-ÿ]+", draft
        )[:20]
        item["heading_lines"] = [
            str(line).strip()
            for line in draft.splitlines()
            if re.match(r"^={2,6}\s*[^=].*={2,6}\s*$", line.strip())
        ]
        item["bytes"] = len(draft.encode("utf-8"))
        report.append(item)
    out = JOB / "evidence" / "section-handoff-check.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(out)
    for item in report:
        print(
            item["id"],
            "bytes", item.get("bytes"),
            "refs", item.get("draft_refs"), "/", item.get("source_refs"),
            "images", item.get("draft_images"),
            "bad", item.get("bad_apostrophe"),
            "forbidden", item.get("forbidden_templates"),
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
