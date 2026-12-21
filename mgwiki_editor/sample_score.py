"""Read-only, resumable scoring of a pinned Wikipedia sample; imports are offline."""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from statistics import mean, median
from typing import Any

from .core import GuardError, Wiki, digest, json_bytes

DEFAULT_SAMPLE = Path(__file__).resolve().parent.parent / "data/wikipedia-sample-1000.json"
COMMON_ENGLISH = (
    "the of on a is in his have by but that to with for an fromare was he which be as it "
    "this first new and she also after at become best from had great into their these "
    "they time who her not one or made would are between"
).split()


def load_sample(path: Path) -> dict[str, Any]:
    """Validate the pinned sample before opening a cache or constructing a Wiki."""
    sample = json.loads(path.read_text(encoding="utf-8"))
    items = sample.get("items", [])
    if sample.get("schema") != 1 or len(items) != 1000 or sample.get("weight") != 1.0:
        raise GuardError("Expected schema 1, 1,000 items and Malagasy weight 1.0.")
    ids = set()
    for item in items:
        if (
            not re.fullmatch(r"Q[1-9][0-9]*", item.get("item", ""))
            or item["item"] in ids
            or item.get("language") not in {"en", "fr"}
            or not isinstance(item.get("title"), str)
            or not item["title"].strip()
            or any(c in item["title"] for c in "|\n\r")
        ):
            raise GuardError("Invalid, duplicate or unsupported sample resolver.")
        ids.add(item["item"])
    if not sample.get("interwiki_languages"):
        raise GuardError("Missing pinned interwiki language codes.")
    return sample


def article_size(text: str, languages: set[str]) -> int:
    """Match Meta's historical character counting, including its comment quirk."""
    interwiki = 0
    start = text.find("[[")
    while start > -1:
        end = text.find("]]", start)
        colon = text.find(":", start)
        if -1 < colon < end and text[start + 2 : colon] in languages:
            newline = text.find("\n", end)
            interwiki += newline - start + 1 if newline > -1 else end - start + 2
        start = text.find("[[", end)
    comments = 0
    start = text.find("<!--")
    while start > -1:
        end = text.find("-->", start)
        if end == -1:
            end = start + 4
        comments += end - start - 4
        start = text.find("<!--", end)
    return len(text) - interwiki - comments


def is_english(text: str) -> bool:
    """Match Meta's heuristic, including the original 'fromare' concatenation."""
    text = re.sub(r"<!--(.|\n|\r)*?-->", "", text)
    text = re.sub(r"<ref(.|\n|\r)*?</ref>", "", text)
    words = text.lower().split()
    frequencies = Counter(re.sub(r'[.?!,":;]', "", word) for word in words)
    count = sum(frequencies[word] for word in COMMON_ENGLISH)
    return bool(words and count > 20 and 100.0 * count / len(words) > 20)


def classify(size: int) -> str:
    """Use weighted characters, not UTF-8 bytes."""
    if size < 0:
        raise GuardError("Negative adjusted character count; manual review required.")
    return (
        "absent"
        if size == 0
        else "stubs"
        if size < 10000
        else "articles"
        if size < 30000
        else "longarticles"
    )


class Collector:
    """Cache exact requests/responses; leave all pacing and cooldowns to Wiki."""

    def __init__(self, output: Path, sample: dict, *, resume=False, offline=False, wiki=None):
        self.output, self.offline, self.wiki = output, offline, wiki
        # This explicitly multi-wiki read-only report is not a translation.
        # Each query uses its own source-bound gateway so incidental discovery
        # still cannot contact other wikis.
        self._query_wikis: dict[str, Wiki] = {}
        self.times: list[str] = []
        if output.exists():
            if not resume and not offline:
                raise GuardError("Output exists; use --resume or choose a fresh directory.")
            pinned = json.loads((output / "sample.json").read_text(encoding="utf-8"))
            if pinned != sample:
                raise GuardError("Sample changed; choose a fresh output directory.")
        else:
            if resume or offline:
                raise GuardError("No cached run to resume.")
            output.mkdir(parents=True)
            self.write_once("sample.json", json_bytes(sample))

    def write_once(self, name: str, data: bytes) -> None:
        """Never overwrite pinned responses or a different existing report."""
        path = self.output / name
        if path.exists():
            if path.read_bytes() != data:
                raise GuardError(f"Existing artifact differs: {path}")
            return
        with path.open("xb") as stream:
            stream.write(data)

    def query(self, language: str, **parameters: Any) -> dict:
        """Only guarded read queries; never retry a failed request in this process."""
        if language not in {"en", "fr", "mg"} or parameters.get("action", "query") != "query":
            raise GuardError("Only read queries on en/fr/mg Wikipedia are supported.")
        parameters = {**parameters, "action": "query", "formatversion": 2}
        request = {"language": language, "parameters": parameters}
        name = f"query-{digest(json_bytes(request))}.json"
        path = self.output / name
        if path.exists():
            record = json.loads(path.read_text(encoding="utf-8"))
            if record.get("request") != request or record.get("sha256") != digest(
                json_bytes(record.get("response"))
            ):
                raise GuardError(f"Corrupt cached response: {path}")
        else:
            if self.offline:
                raise GuardError(f"Offline cache incomplete: {name}")
            wiki = self.wiki
            if wiki is None:
                if language not in self._query_wikis:
                    self._query_wikis[language] = Wiki()
                wiki = self._query_wikis[language]
            response = wiki.site(language).simple_request(**parameters).submit()
            if "error" in response or "continue" in response or "warnings" in response:
                raise GuardError("Incomplete API response; refusing partial score.")
            record = {
                "request": request,
                "response": response,
                "retrieved_at": datetime.now(UTC).isoformat(),
                "sha256": digest(json_bytes(response)),
            }
            self.write_once(name, json_bytes(record))
        self.times.append(record["retrieved_at"])
        response = record["response"]
        if not isinstance(response.get("query", {}).get("pages"), list):
            raise GuardError("Unexpected page response; refusing partial score.")
        return response["query"]


def page_map(query: dict) -> tuple[dict, dict]:
    """Index pages and API-reported normalization/redirect aliases."""
    pages = {page["title"]: page for page in query["pages"]}
    aliases = {}
    for kind in ("normalized", "redirects"):
        aliases.update({row["from"]: row["to"] for row in query.get(kind, [])})
    return pages, aliases


def resolve(title: str, aliases: dict) -> str:
    """Follow only explicitly returned aliases; reject cycles."""
    seen = set()
    while title in aliases:
        if title in seen:
            raise GuardError("API redirect cycle.")
        seen.add(title)
        title = aliases[title]
    return title


def calculate(sample: dict, collector: Collector) -> tuple[dict, list[dict]]:
    """Resolve exact item IDs, retrieve mainspace text and score a complete sample."""
    targets = {}
    groups = defaultdict(list)
    for item in sample["items"]:
        groups[item["language"]].append(item)
    for language, items in sorted(groups.items()):
        for start in range(0, len(items), 50):
            batch = items[start : start + 50]
            query = collector.query(
                language,
                titles="|".join(item["title"] for item in batch),
                prop="pageprops|langlinks",
                ppprop="wikibase_item",
                lllang="mg",
                lllimit="max",
            )
            pages, aliases = page_map(query)
            for item in batch:
                page = pages.get(resolve(item["title"], aliases), {})
                if page.get("pageprops", {}).get("wikibase_item") != item["item"]:
                    raise GuardError(
                        f"Resolver changed for {item['item']}; update sample resolver.",
                    )
                links = page.get("langlinks", [])
                targets[item["item"]] = next(
                    (link["title"] for link in links if link["lang"] == "mg"),
                    None,
                )
    titles = sorted({title for title in targets.values() if title})
    pages, aliases = {}, {}
    for start in range(0, len(titles), 50):
        query = collector.query(
            "mg",
            titles="|".join(titles[start : start + 50]),
            redirects=1,
            prop="revisions",
            rvprop="ids|timestamp|content",
            rvslots="main",
        )
        batch_pages, batch_aliases = page_map(query)
        pages.update(batch_pages)
        aliases.update(batch_aliases)
    rows = []
    for item in sample["items"]:
        title = targets[item["item"]]
        resolved = resolve(title, aliases) if title else None
        page = pages.get(resolved, {})
        if title and (not page or page.get("invalid") or page.get("ns") != 0):
            raise GuardError(f"Invalid or non-mainspace target: {title}")
        revision = next(iter(page.get("revisions", [])), {})
        text = revision.get("slots", {}).get("main", {}).get("content")
        if (
            title
            and not page.get("missing")
            and (not isinstance(text, str) or not revision.get("revid"))
        ):
            raise GuardError(f"Missing/hidden revision content: {title}")
        text = text or ""
        size = article_size(text, set(sample["interwiki_languages"]))
        rows.append(
            {
                "item": item["item"],
                "label": item["label"],
                "title": title,
                "resolved_title": resolved,
                "revision_id": revision.get("revid"),
                "timestamp": revision.get("timestamp"),
                "raw_chars": len(text),
                "weighted_chars": size,
                "category": classify(size),
                "english_excluded": is_english(text),
            }
        )
    counts = dict.fromkeys(("absent", "stubs", "articles", "longarticles"), 0)
    sizes = []
    for row in rows:
        if not row["english_excluded"]:
            counts[row["category"]] += 1
            if row["category"] != "absent":
                sizes.append(row["weighted_chars"])
    raw = counts["stubs"] + 4 * counts["articles"] + 9 * counts["longarticles"]
    included = sum(counts.values())
    if not included:
        raise GuardError("No scorable sample entries.")
    score = 100 * raw / (included * 9)
    report = {
        "sample_sha256": digest(json_bytes(sample)),
        "sample_source": sample["source"],
        "method_source": sample["method_source"],
        "sample_count": len(rows),
        "weight": 1.0,
        "retrieval_started_at": min(collector.times),
        "retrieval_finished_at": max(collector.times),
        "counts": counts,
        "english_excluded": len(rows) - included,
        "mean_article_size": mean(sizes) if sizes else None,
        "median_article_size": median(sizes) if sizes else None,
        "raw_score": raw,
        "score": score,
        "score_fixed_1000": raw / 90,
        "rank_against_reference": 1 + sum(s > score for s in sample["reference"]["other_scores"]),
        "reference_date": sample["reference"]["date"],
        "change_from_reference": score - sample["reference"]["mg_score"],
    }
    return report, rows


def main(argv: list[str] | None = None) -> int:
    """Run explicitly; neither imports nor offline rescoring contact Wikimedia."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample", type=Path, default=DEFAULT_SAMPLE)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--resume", action="store_true", help="Reuse a partial run after cooldown")
    parser.add_argument("--offline", action="store_true", help="Require all reads already cached")
    args = parser.parse_args(argv)
    try:
        sample = load_sample(args.sample)
        collector = Collector(args.output, sample, resume=args.resume, offline=args.offline)
        report, rows = calculate(sample, collector)
        report_name = "report.json"
        existing_report = collector.output / report_name
        if args.offline and existing_report.is_file():
            legacy = {
                key: value
                for key, value in report.items()
                if key not in {"mean_article_size", "median_article_size"}
            }
            if existing_report.read_bytes() == json_bytes(legacy):
                report_name = "report-with-sizes.json"
        collector.write_once(report_name, json_bytes(report))
        collector.write_once("articles.json", json_bytes(rows))
        csv_text = io.StringIO(newline="")
        writer = csv.DictWriter(csv_text, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
        collector.write_once("articles.csv", csv_text.getvalue().encode("utf-8"))
        print(json.dumps(report, ensure_ascii=False, indent=2))
    except Exception as exc:
        parser.exit(1, f"Stopped: {exc}\nCache preserved. No automatic retry; respect cooldown.\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
