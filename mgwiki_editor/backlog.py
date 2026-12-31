"""Read-only cron preflight and pre-review draft housekeeping."""

import json
import os
import re
import tempfile
from pathlib import Path

from .core import (
    ACCOUNT,
    GuardError,
    Wiki,
    job_path,
    require_translation_language,
    sandbox_title,
    title,
)


def signal(data: dict) -> None:
    """Record only structured outcomes for this cron turn, outside article evidence."""
    name = os.getenv("MGWIKI_BACKLOG_SIGNAL", "")
    if not re.fullmatch(r"[a-z0-9.-]+\.json", name):
        return
    job = job_path(os.environ["MGWIKI_BACKLOG_JOB"])
    directory = Path.cwd() / "runs" / "backlog-control" / job.name
    if directory.is_dir() and directory.resolve() == directory:
        with (directory / name).open("a", encoding="utf-8") as out:
            out.write(json.dumps(data) + "\n")


def record_transient(exc: Exception) -> None:
    """Do not classify arbitrary article text, provider errors or missing words."""
    if isinstance(exc, (TimeoutError, ConnectionError)) or re.search(
        r"Wikimedia (?:overloaded|HTTP 5\d\d)|\(server_cooldown\)|service unavailable",
        str(exc),
        re.I,
    ):
        signal({"temporary": True})


def _pages(data: dict) -> list[dict]:
    pages = data.get("query", {}).get("pages")
    if not isinstance(pages, list) or not pages or not all(isinstance(p, dict) for p in pages):
        raise GuardError("Incomplete backlog page metadata.")
    return pages


def destination_status(wiki: Wiki, target: str) -> dict:
    """Never follow a sandbox redirect. Check old bot translations even after moves."""
    target = title(target)
    sandbox = sandbox_title(target)
    site = wiki.site("mg")
    data = site.simple_request(
        action="query",
        titles=f"{target}|{sandbox}",
        prop="info|pageprops",
        ppprop="wikibase_item",
        formatversion=2,
    ).submit()
    pages = {p["ns"]: p for p in _pages(data)}
    if set(pages) != {0, 2} or pages[2]["title"] != sandbox:
        raise GuardError("Unexpected backlog destination or namespace.")
    main = pages[0]
    result = dict(
        target_title=main["title"],
        target_qid=main.get("pageprops", {}).get("wikibase_item"),
        exists=not main.get("missing"),
        chars=0,
        revision_id=main.get("lastrevid"),
    )
    if pages[2].get("redirect") and pages[2].get("lastrevid"):
        return {**result, "finished": "sandbox-redirect", "evidence": pages[2]["lastrevid"]}
    if main.get("redirect"):
        raise GuardError("Existing Malagasy title is a redirect; review topic identity.")
    present = [p["title"] for p in pages.values() if not p.get("missing")]
    # rvuser filters page history on the server. An arbitrary bot edit (e.g.
    # formatting) is not proof of translation. Require the harness attribution.
    for name in present:
        history = site.simple_request(
            action="query",
            titles=name,
            prop="revisions",
            rvuser=ACCOUNT,
            rvprop="ids|user|comment",
            rvlimit=50,
            formatversion=2,
        ).submit()
        page = _pages(history)[0]
        if page.get("title") != name or page.get("missing"):
            raise GuardError("Destination changed during backlog history check.")
        for rev in page.get("revisions", []):
            if (
                rev.get("user") == ACCOUNT
                and rev.get("revid")
                and re.match(
                    r"^Dika amin' ny teny malagasy: https://[a-z-]+\.wikipedia\.org/"
                    r"w/index\.php\?oldid=\d+",
                    rev.get("comment", ""),
                )
            ):
                return {**result, "finished": "prior-translation", "evidence": rev["revid"]}
    if result["exists"]:
        result["chars"] = len(wiki.snapshot("mg", main["title"])["text"])
    return result


def preflight(wiki: Wiki, language: str, source: str, qid: str) -> dict:
    """Follow source-wiki article redirects; keep the original QID for queue tracking."""
    require_translation_language(language)
    data = (
        wiki.site(language)
        .simple_request(
            action="query",
            titles=title(source),
            redirects=1,
            prop="langlinks|pageprops|info",
            lllang="mg",
            ppprop="wikibase_item|disambiguation",
            formatversion=2,
        )
        .submit()
    )
    pages = _pages(data)
    page = pages[0]
    props = page.get("pageprops", {})
    query = data["query"]
    redirects = query.get("redirects", [])
    expected = title(source)
    for edge in query.get("normalized", []) + redirects:
        if edge.get("from") != expected or not edge.get("to") or edge.get("tointerwiki"):
            raise GuardError("Incomplete or non-local source redirect chain.")
        expected = edge["to"]
    source_qid = props.get("wikibase_item")
    if (
        len(pages) != 1
        or page.get("ns") != 0
        or page.get("missing")
        or page.get("redirect")
        or "disambiguation" in props
        or page.get("title") != expected
        or (not redirects and source_qid != qid)
        or not re.fullmatch(r"Q[1-9][0-9]*", qid)
    ):
        raise GuardError("Source missing, ambiguous or different from requested Wikidata item.")
    resolved = title(page["title"])
    target = next((r["title"] for r in page.get("langlinks", []) if r["lang"] == "mg"), None)
    result = destination_status(wiki, target) if target else {"exists": False, "chars": 0}
    return {
        **result,
        "source_language": language,
        "source_title": resolved,
        "source_qid": source_qid,
        "qid": qid,
    }


def clean_before_audit(job: Path) -> bool:
    """Remove terminal line endings only before review, never from frozen artifacts."""
    root = job_path(job)
    path = root / "draft.wiki"
    if path.is_symlink() or not path.is_file() or not (root / "job.json").is_file():
        raise GuardError("Expected initialized backlog draft.")
    original = path.read_bytes()
    clean = original.rstrip(b"\r\n")
    if not clean or clean == original:
        return False
    if any(
        (root / name).exists() or (root / name).is_symlink()
        for name in (
            "proposal.json",
            "receipt.json",
            "editorial-state.json",
            "preview.html",
        )
    ) or any(json.loads((root / "review.json").read_bytes()).values()):
        raise GuardError("Draft already reviewed or frozen; refusing newline cleanup.")
    with tempfile.NamedTemporaryFile(dir=root, delete=False) as out:
        out.write(clean)
    try:
        if path.read_bytes() != original:
            raise GuardError("Draft changed during cleanup.")
        os.replace(out.name, path)
    finally:
        Path(out.name).unlink(missing_ok=True)
    return True
