"""Adapt English wikilinks in an adapted source to verified Malagasy targets.

Read-only local transformation:
- [[Target|label]] -> [[mgTarget|label]] when a verified mg langlink exists
- unmapped mainspace links -> plain label text (never a wrong/invented link)
- File:/Sary:/Category:/Sokajy:/interwiki links are preserved unchanged
- the See also section is preserved unchanged for worker title translation
- {{main|...}} -> {{lahatsoratra antsipirihany|mgTarget}} for verified targets,
  otherwise dropped (recorded omission)
- HTML comments are removed

Usage: python3 scripts/adapt_links.py JOB
Writes JOB/source-final.wiki and JOB/link-adaptation-report.md
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

KEEP_PREFIXES = (
    "file:",
    "image:",
    "sary:",
    "category:",
    "sokajy:",
    "media:",
    "wikt:",
    "wiktionary:",
    "commons:",
    "w:",
    "s:",
)


def load_map(path: Path) -> tuple[dict[str, str], dict[str, str]]:
    exact: dict[str, str] = {}
    lower: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or "\t" not in line:
            continue
        src, _, dst = line.partition("\t")
        src, dst = src.strip(), dst.strip()
        if not dst:
            continue
        exact[src] = dst
        lower.setdefault(src.lower(), dst)
    return exact, lower


def lookup(target: str, exact: dict[str, str], lower: dict[str, str]) -> str | None:
    target = target.replace("_", " ").strip()
    if target in exact:
        return exact[target]
    return lower.get(target.lower())


def main(job: Path) -> int:
    text = (job / "source-adapted.wiki").read_text(encoding="utf-8")
    exact, lower = load_map(job / "link-map.tsv")

    # Drop editor-facing HTML comments (they reference English pages).
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)

    dropped_links: dict[str, int] = {}
    mapped_links: dict[str, str] = {}
    dropped_mains: list[str] = []
    kept_mains: list[str] = []

    # Split off the See also section; leave it untouched.
    marker = "== See also =="
    idx = text.find(marker)
    head, tail = (text[:idx], text[idx:]) if idx >= 0 else (text, "")

    # {{main|...}} hatnotes.
    def main_fn(m: re.Match[str]) -> str:
        targets = [t.strip() for t in m.group(1).split("|") if t.strip()]
        chosen: list[str] = []
        for t in targets:
            mg = lookup(t, exact, lower)
            if mg:
                chosen.append(mg)
            else:
                dropped_mains.append(t)
        if not chosen:
            return ""
        kept_mains.extend(chosen)
        return "{{lahatsoratra antsipirihany|" + "|".join(chosen) + "}}"

    head = re.sub(r"\{\{main\|((?:[^{}]|\{\{[^{}]*\}\})*)\}\}", main_fn, head)

    def link_fn(m: re.Match[str]) -> str:
        body = m.group(1)
        if body.startswith(":"):
            return m.group(0)  # leading colon: intentional non-link or category link
        target, sep, label = body.partition("|")
        target = target.strip()
        low = target.lower()
        if low.startswith(KEEP_PREFIXES):
            return m.group(0)
        if ":" in target and re.match(r"^[a-z-]{2,12}:", target):
            return m.group(0)  # interwiki / namespace-ish
        base, _, _anchor = target.partition("#")
        label = label.strip()
        mg = lookup(base, exact, lower)
        if mg:
            mapped_links[base] = mg
            return "[[" + mg + "|" + label + "]]" if label else "[[" + mg + "]]"
        dropped_links[base] = dropped_links.get(base, 0) + 1
        return label if label else base

    head = re.sub(r"\[\[([^\[\]]+?)\]\]", link_fn, head)
    text = head + tail
    (job / "source-final.wiki").write_text(text, encoding="utf-8")

    lines = ["# Link adaptation report", ""]
    lines.append(f"- mapped wikilinks: {len(mapped_links)}")
    lines.append(f"- de-linked (unmapped, plain text): {sum(dropped_links.values())}"
                 f" occurrences, {len(dropped_links)} distinct")
    lines.append(f"- kept {{lahatsoratra antsipirihany}}: {len(kept_mains)}")
    lines.append(f"- dropped {{main}} hatnotes: {len(dropped_mains)}")
    lines.append("")
    lines.append("## Dropped hatnote targets")
    for t in sorted(set(dropped_mains)):
        lines.append(f"- {t}")
    lines.append("")
    lines.append("## Top de-linked targets")
    for t, c in sorted(dropped_links.items(), key=lambda x: (-x[1], x[0]))[:40]:
        lines.append(f"- {c}x {t}")
    (job / "link-adaptation-report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"wrote source-final.wiki ({len(text)} bytes)")
    print(f"mapped={len(mapped_links)} delinked_occurrences={sum(dropped_links.values())} "
          f"distinct={len(dropped_links)} kept_main={len(kept_mains)} dropped_main={len(dropped_mains)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
