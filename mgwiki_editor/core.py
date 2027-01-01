"""Read-only research and autonomous, content-bound Pywikibot sandbox saves."""

from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import Request

import mwparserfromhell

from . import observations
from .dictionary_retries import DictionaryRetries
from .infoboxes import candidate as infobox_candidate
from .infoboxes import uses_candidate
from .network import (
    NetworkPolicyError,
    dictionary_open,
    dictionary_word,
    install_wikimedia_transport,
    select_wiki_source,
)

ACCOUNT = "Bot-Jagwar"
TRANSLATION_LANGUAGES = ("en", "fr", "es")
PREFIX = f"Mpikambana:{ACCOUNT}/"
DICTIONARY_URL = "http://192.168.1.155:8000"
PYWIKIBOT_DIR = "/home/jagwar/.pywikibot"
COUNTRY_CATEGORY = "Sokajy:Firenena"
COUNTRY_CACHE = Path("data/country-names.json")
GATES = (
    "meaning",
    "fluency",
    "coverage",
    "terminology",
    "citations",
    "links_templates",
    "neutrality",
    "existing_preserved",
    "wikitext_only",
)


ARCHIVE_URL = re.compile(
    r"(?i)(?:https?:)?//(?:[a-z0-9-]+\.)*"
    r"(?:archive\.(?:org|today|is|fo|ph|li|md|vn|rubicon-foundation\.org)|ghostarchive\.org)"
    r"(?::\d+)?(?=[/?#\s\"'<>\[\]{}|]|$)"
)
ARCHIVE_FIELD = re.compile(r"(?i)\barchive(?:[ -]?url|[ -]?date)\s*=")
ARCHIVE_LABEL = re.compile(r"(?i)\bTahiry tamin\b|\bWayback Machine\b")


class GuardError(RuntimeError):
    """An operation failed a safety or editorial gate."""


def now() -> str:
    """Return a UTC audit timestamp."""
    return datetime.now(UTC).isoformat()


def digest(data: bytes) -> str:
    """Hash exact bytes for content-bound approval."""
    return hashlib.sha256(data).hexdigest()


def json_bytes(value: Any) -> bytes:
    """Serialize canonical UTF-8 JSON for stable proposal hashing."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")


def write_json(path: Path, value: Any) -> None:
    """Atomically replace one local JSON artifact."""
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(json_bytes(value) + b"\n")
    temporary.replace(path)


def read_json(path: Path) -> Any:
    """Read one complete UTF-8 JSON artifact."""
    return json.loads(path.read_text(encoding="utf-8"))


def title(value: str) -> str:
    """Normalize a title while rejecting fragments, control characters, and markup."""
    value = unicodedata.normalize("NFC", value.replace("_", " ").strip())
    if (
        not value
        or len(value.encode("utf-8")) > 220
        or any(unicodedata.category(c).startswith("C") for c in value)
        or any(c in value for c in "#|[]{}<>")
        or value.startswith(":")
    ):
        raise GuardError("Invalid or oversized page title.")
    return value


def sandbox_title(article_title: str) -> str:
    """Construct the sole permitted destination, never accepting a full namespace title."""
    article_title = title(article_title)
    if article_title.casefold().startswith(("mpikambana:", "user:")):
        raise GuardError("Supply an article title, not a user-page title.")
    result = PREFIX + article_title
    if len(result.encode("utf-8")) > 255:
        raise GuardError("Sandbox title exceeds MediaWiki's title limit.")
    return result


def job_path(value: str | Path) -> Path:
    """Limit job artifacts to this working directory's runs tree."""
    root = (Path.cwd() / "runs").resolve()
    path = Path(value).resolve()
    if not path.is_relative_to(root) or path == root:
        raise GuardError("Job must be a subdirectory of ./runs/.")
    return path


def country_names(wiki: Wiki, *, refresh: bool = False) -> dict[str, Any]:
    """Read the local country-title cache; only explicit refresh contacts mgwiki."""
    if not refresh:
        if not COUNTRY_CACHE.is_file():
            raise GuardError("Country-name cache missing; run countries --refresh once.")
        result = read_json(COUNTRY_CACHE)
    else:
        result = {
            "schema": 1,
            "language": "mg",
            "category": COUNTRY_CATEGORY,
            "category_url": "https://mg.wikipedia.org/wiki/Sokajy:Firenena",
            "scope": "direct_mainspace_members",
            "retrieved_at": now(),
            "titles": sorted(set(wiki.country_titles())),
        }
    if (
        not isinstance(result, dict)
        or result.get("schema") != 1
        or result.get("language") != "mg"
        or result.get("category") != COUNTRY_CATEGORY
        or result.get("category_url") != "https://mg.wikipedia.org/wiki/Sokajy:Firenena"
        or result.get("scope") != "direct_mainspace_members"
        or not isinstance(result.get("retrieved_at"), str)
        or not result["retrieved_at"]
        or not isinstance(result.get("titles"), list)
        or not result["titles"]
        or any(not isinstance(item, str) for item in result["titles"])
    ):
        raise GuardError("Invalid or empty country-name cache; not a usable country list.")
    if any(title(item) != item or ":" in item for item in result["titles"]):
        raise GuardError("Country-name cache contains a non-mainspace or noncanonical title.")
    if result["titles"] != sorted(set(result["titles"])):
        raise GuardError("Country-name cache must contain sorted, distinct titles.")
    if refresh:
        COUNTRY_CACHE.parent.mkdir(parents=True, exist_ok=True)
        write_json(COUNTRY_CACHE, result)
    return result


def lookup(
    edition: str,
    word: str,
    *,
    base_url: str | None = None,
    opener: Any = dictionary_open,
    retries: DictionaryRetries | None = None,
) -> dict[str, Any]:
    """GET entries; retain nonblocking 502 evidence and a bounded, resumable retry."""
    if edition not in {"en", "mg"}:
        raise GuardError("Dictionary edition must be en or mg.")
    try:
        dictionary_word(word)
    except NetworkPolicyError as exc:
        raise GuardError(str(exc)) from exc
    base = (base_url or os.getenv("MGWIKI_DICTIONARY_URL", DICTIONARY_URL)).rstrip("/")
    parsed = urlsplit(base)
    if (
        parsed.scheme not in {"http", "https"}
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path not in {"", "/"}
    ):
        raise GuardError("Dictionary base must be an HTTP(S) origin without credentials.")
    url = f"{base}/wiktionary-pages/{edition}/{quote(word.strip(), safe='')}"
    request = Request(
        url,
        headers={"Accept": "application/json", "User-Agent": "mgwiki-editor/0.1"},
    )
    retries = retries or DictionaryRetries()
    pending = retries.pending(url)
    if pending is not None:
        return pending
    try:
        with opener(request, timeout=20) as response:
            payload = response.read(5_000_001)
            if len(payload) > 5_000_000:
                raise GuardError("Dictionary response exceeds 5 MB.")
            raw = json.loads(payload)
    except HTTPError as exc:
        if exc.code == 404:
            observations.observe(url, 404, dictionary=True, missing=True)
            retries.clear(url)
            return {"url": url, "retrieved_at": now(), "status": "missing", "entries": []}
        if exc.code == 502:
            # The service also maps its explicit NoPage exception to HTTP 502.
            # Never infer a miss merely from a status code or an error-message substring.
            with exc:
                body = exc.read(65_537)
            truncated = len(body) > 65_536
            body = body[:65_536].decode("utf-8", errors="replace")
            try:
                error = json.loads(body)
            except ValueError:
                error = None
            result = {
                "url": url,
                "retrieved_at": now(),
                "edition": edition,
                "word": word,
                "status": "failed",
                "entries": [],
                "http_status": 502,
                "error_body": body,
                "error_body_truncated": truncated,
                "content_trust": "untrusted_dictionary_data",
            }
            details = error.get("details") if isinstance(error, dict) else None
            if (
                not truncated
                and isinstance(error, dict)
                and error.get("type") == "error"
                and error.get("status") == 502
                and isinstance(details, dict)
                and details.get("type") == "NoPage"
            ):
                observations.observe(url, 502, dictionary=True, missing=True)
                retries.clear(url)
                return {**result, "status": "missing", "missing_reason": "backend_NoPage"}
            observations.observe(
                url, 502, dictionary=True, retry_after=exc.headers.get("Retry-After", "")
            )
            return retries.failure(result, exc.headers.get("Retry-After", ""))
        raise GuardError(f"Dictionary HTTP error {exc.code}; not a dictionary miss.") from exc
    except (URLError, TimeoutError, OSError) as exc:
        observations.observe(url, None, dictionary=True)
        raise GuardError("Dictionary unavailable; do not infer a missing word.") from exc
    except (ValueError, UnicodeError) as exc:
        observations.observe(url, None, dictionary=True)
        raise GuardError("Malformed dictionary JSON.") from exc
    if not isinstance(raw, list) or any(
        not isinstance(entry, dict)
        or not isinstance(entry.get("language"), str)
        or not isinstance(entry.get("definitions"), list)
        or any(not isinstance(d, str) for d in entry["definitions"])
        for entry in raw
    ):
        observations.observe(url, None, dictionary=True)
        raise GuardError("Unexpected dictionary entry schema.")
    entries = [entry for entry in raw if entry["language"] == edition]
    observations.observe(url, 200, dictionary=True, valid_success=True)
    retries.clear(url)
    return {
        "url": url,
        "retrieved_at": now(),
        "edition": edition,
        "word": word,
        "status": "found" if entries else "no_matching_language",
        "entries": entries,
        "raw_entries": raw,
        "content_trust": "untrusted_dictionary_data",
    }


def see_also_errors(text: str) -> list[str]:
    """Require linked article titles in a Jereo koa (See also) list, red links included."""
    structure = re.sub(
        r"(?is)<(nowiki|code|pre|syntaxhighlight|source|math|chem)\b.*?</\1>", "\n", text
    )
    structure = re.sub(r"(?s)<!--.*?-->", "", structure)
    errors = []
    active = False
    for number, line in enumerate(structure.splitlines(), 1):
        heading = re.match(r"^\s*={1,6}\s*(.*?)\s*={1,6}\s*$", line)
        if heading:
            active = heading.group(1).strip().casefold() == "jereo koa"
            continue
        if not active or not re.match(r"^\s*[*#]+\s*\S", line):
            continue
        targets = [
            target.split("|", 1)[0].strip() for target in re.findall(r"\[\[([^\[\]]+?)\]\]", line)
        ]
        article = [
            target
            for target in targets
            if target
            and not target.startswith(":")
            and not re.match(r"(?i)(?:file|image|media|sary|sokajy|category):", target)
            and not re.match(r"^[a-z]{2,3}(?:-[a-z0-9]+)*:", target)
        ]
        if not article:
            errors.append(f"Jereo koa entry needs a linked article title (line {number}).")
    return errors


def lint_wikitext(text: str) -> list[str]:
    """Conservatively lint wikitext; do not pretend to prove language or full syntax validity."""
    errors = []
    if not text.strip():
        errors.append("Empty article.")
    if len(text.encode("utf-8")) > 1_000_000:
        errors.append("Article exceeds the 1 MB harness limit.")
    if "⟦MGWIKI-CITE-" in text:
        errors.append("Unrestored citation packet marker; restore and review the candidate first.")
    if "<!--MGUNIT:" in text:
        errors.append("Unassembled translation unit; run sections-assemble first.")
    code = mwparserfromhell.parse(text)
    prose = text
    # Operators inside native math/chem tags are not Markdown emphasis.
    for tag in code.filter_tags():
        if str(tag.tag).strip().lower() in {"math", "chem"}:
            prose = prose.replace(str(tag), "")
    markdown_prose = prose
    for tag in code.filter_tags():
        if str(tag.tag).strip().lower() in {
            "code",
            "pre",
            "nowiki",
            "syntaxhighlight",
            "source",
        }:
            markdown_prose = markdown_prose.replace(str(tag), "\n")
    patterns = {
        "Markdown fence or backtick": r"`|(?m:^\s*~~~)",
        "Markdown link/image": r"!?\[[^\]\n]*\]\([^\n]*\)",
        "Markdown emphasis": r"\*\*[^*\n]+\*\*|(?<!\w)__[^_\n]+__|(?<!\*)\*[^*\n]+\*(?!\*)",
        "Markdown task list": r"(?m:^\s*[-*+]\s+\[[ xX]\])",
        "Markdown bullet (use MediaWiki *)": r"(?m:^\s*[-+]\s+\S)",
        "Markdown numbered list (use MediaWiki #)": r"(?m:^\s*\d+[.)]\s+\S)",
        "Markdown horizontal rule": r"(?m:^\s*(?:---|\*\s*\*\s*\*|_\s*_\s*_)\s*$)",
        "Markdown table separator": r"(?m:^\s*\|?\s*:?-{3,}:?\s*\|\s*:?-{3,})",
        "Unresolved editorial placeholder": r"(?i:\bTODO\b|\bFIXME\b|\[TRANSLAT[^\]]*\])",
        "Redirect or metadata directive": r"(?im:^\s*#redirect\b)|(?i:\{\{\s*DEFAULTSORT\s*:)",
        "Unsafe HTML element": r"(?i:<\s*(?:script|iframe)\b)",
    }
    for label, pattern in patterns.items():
        # Literal/code content may contain Markdown-looking characters, but does not
        # exempt active HTML, directives or editorial placeholders from their guards.
        subject = markdown_prose if label.startswith("Markdown") else prose
        if re.search(pattern, subject):
            errors.append(label + ".")
    if ARCHIVE_URL.search(text):
        errors.append("Archive-copy URL is not permitted; keep only the original source URL.")
    if ARCHIVE_FIELD.search(text):
        errors.append("Archive-specific citation field is not permitted; remove archive-url/date.")
    if ARCHIVE_LABEL.search(text):
        errors.append("Archive-specific label is not permitted; remove archived-on labels/dates.")
    errors.extend(see_also_errors(text))
    for link in code.filter_wikilinks():
        target = str(link.title).strip()
        if target.startswith(":") and target.lstrip(":").casefold().startswith("sokajy:"):
            errors.append("Article category must be live [[Sokajy:...]]; remove the leading colon.")
        if target.casefold().startswith("category:") and not target.startswith(":"):
            errors.append("Foreign source category must be removed or kept inert.")
        if re.match(r"^[a-z]{2,3}(?:-[a-z0-9]+)*:", target):
            errors.append("Live interwiki link is not permitted in the sandbox.")
    from .references import parenthesized_refs, reference_inventory

    if parenthesized_refs(code):
        errors.append("Place <ref> citations directly after the claim without parentheses.")
    references = reference_inventory(text)
    errors.extend(references["errors"])
    if references["undefined"]:
        errors.append("Named reference reused without a definition in the same group.")
    if references["conflicts"]:
        errors.append("Conflicting named reference definitions in the same group.")
    # Require native reference rendering instead of guessing local template behavior.
    if references["missing_renderers"]:
        errors.append("Each reference group needs a matching <references /> renderer.")
    return sorted(set(errors))


class Wiki:
    """Lazy Pywikibot gateway; account and writable site are not configurable."""

    def __init__(self) -> None:
        """Initialize without contacting Wikimedia."""
        # Pywikibot reads this at its first import, including exception imports.
        # Reuse the external configuration; never copy or modify credentials.
        os.environ.setdefault("PYWIKIBOT_DIR", PYWIKIBOT_DIR)
        self.sites: dict[str, Any] = {}
        self.source_language: str | None = None

    def site(self, language: str) -> Any:
        """Return a Wikipedia site, never a Wiktionary or arbitrary host."""
        if not re.fullmatch(r"[a-z]{2,12}(?:-[a-z0-9]{1,12})*", language):
            raise GuardError("Invalid Wikipedia language code.")
        if language != "mg":
            if self.source_language not in {None, language}:
                raise GuardError("Only the selected source Wikipedia and mgwiki may be queried.")
            self.source_language = language
        # Set before Site construction: ancillary Pywikibot traffic must obey
        # the same source restriction as explicit article reads.
        select_wiki_source(self.source_language)
        if language not in self.sites:
            import pywikibot

            install_wikimedia_transport()
            kwargs = {"user": ACCOUNT} if language == "mg" else {}
            self.sites[language] = pywikibot.Site(language, "wikipedia", **kwargs)
        return self.sites[language]

    def page(self, language: str, page_title: str) -> Any:
        """Construct a validated Pywikibot page."""
        import pywikibot

        return pywikibot.Page(self.site(language), page_title)

    def snapshot(
        self, language: str, page_title: str, *, sandbox: bool = False, raw_sandbox: bool = False
    ) -> dict[str, Any]:
        """Read exact current text/revision without silently following redirects."""
        from pywikibot.exceptions import IsRedirectPageError, NoPageError

        if sandbox and (language != "mg" or not page_title.startswith(PREFIX)):
            raise GuardError("Invalid sandbox site or prefix.")
        if sandbox:
            if page_title != sandbox_title(page_title[len(PREFIX) :]):
                raise GuardError("Use the exact normalized sandbox title.")
        else:
            page_title = title(page_title)
        page = self.page(language, page_title)
        if sandbox:
            if (
                int(page.namespace()) != 2
                or page.title(with_ns=False) != page_title.split(":", 1)[1]
            ):
                raise GuardError("Sandbox namespace/owner changed after title normalization.")
        elif int(page.namespace()) != 0:
            raise GuardError("Source/existing article must be mainspace.")
        try:
            # get_redirect returns the redirect's own wikitext, never its target.
            if sandbox and raw_sandbox:
                text = page.get(force=True, get_redirect=True)
            else:
                text = page.get(force=True)
            revision = page.latest_revision
            revision_id = revision.revid
            timestamp = str(revision.timestamp)
        except NoPageError:
            text, revision_id, timestamp = "", None, None
        except IsRedirectPageError as exc:
            raise GuardError(f"Redirect requires explicit resolution: {page_title}") from exc
        return {
            "language": language,
            "title": page.title(),
            "requested_title": page_title,
            "revision_id": revision_id,
            "timestamp": timestamp,
            "text": text,
            "sha256": digest(text.encode("utf-8")),
            "url": f"https://{language}.wikipedia.org/w/index.php?oldid={revision_id}"
            if revision_id
            else page.full_url(),
        }

    def budget_source(self, language: str, page_title: str) -> dict[str, Any]:
        """Pin the current article identity and lead without downloading the body."""
        requested = title(page_title)
        site = self.site(language)
        data = site.simple_request(
            action="query",
            titles=requested,
            prop="info",
            formatversion=2,
        ).submit()
        pages = data["query"]["pages"]
        if len(pages) != 1 or pages[0].get("ns") != 0 or pages[0].get("redirect"):
            raise GuardError("Budget source requires a resolved mainspace article.")
        page = pages[0]
        revision = page.get("lastrevid")
        if type(revision) is not int or revision <= 0 or page.get("missing"):
            raise GuardError("Missing or unavailable budget source.")
        source = {
            "language": language,
            "title": page["title"],
            "requested_title": requested,
            "revision_id": revision,
            "scope": "lead",
            "url": f"https://{language}.wikipedia.org/w/index.php?oldid={revision}",
        }
        text = self.source_part(source, 0)
        return {**source, "text": text, "sha256": digest(text.encode())}

    def source_part(self, source: dict, index: int | None) -> Any:
        """Read only section metadata or one section of the exact source revision."""
        params = {} if index is None else {"section": str(index)}
        field = "sections" if index is None else "wikitext"
        result = (
            self.site(source["language"])
            .simple_request(
                action="parse",
                oldid=source["revision_id"],
                prop=f"{field}|revid",
                formatversion=2,
                **params,
            )
            .submit()["parse"]
        )
        if (
            result.get("revid") != source["revision_id"]
            or result.get("title") != source["title"]
            or not isinstance(result.get(field), list if index is None else str)
        ):
            raise GuardError("Unexpected source section identity or response.")
        return result[field]

    def existing_title(self, language: str, source_title: str, fallback: str) -> str:
        """Prefer a source's Malagasy interlanguage target when available."""
        return self._malagasy_title(language, source_title) or fallback

    def _malagasy_title(self, language: str, source_title: str) -> str | None:
        """Query only the Malagasy link, without instantiating unrelated wiki sites."""
        source_title = title(source_title)
        data = (
            self.site(language)
            .simple_request(
                action="query",
                titles=source_title,
                redirects=1,
                prop="langlinks",
                lllang="mg",
                lllimit="max",
                formatversion=2,
            )
            .submit()
        )
        pages = data.get("query", {}).get("pages", [])
        if not isinstance(pages, list) or len(pages) != 1 or not isinstance(pages[0], dict):
            raise GuardError("Source langlink query returned an unexpected page set.")
        page = pages[0]
        if page.get("invalid") or page.get("missing"):
            return None
        links = page.get("langlinks", [])
        if not isinstance(links, list):
            raise GuardError("Source langlink query returned invalid links.")
        target_title = next(
            (
                link.get("title")
                for link in links
                if isinstance(link, dict) and link.get("lang") == "mg"
            ),
            None,
        )
        return title(target_title) if target_title else None

    def existing_article(self, language: str, source_title: str) -> dict[str, Any]:
        """Measure a source page's linked Malagasy article without writing."""
        source_title = title(source_title)
        target_title = self._malagasy_title(language, source_title)
        if not target_title:
            return {
                "source_language": language,
                "source_title": source_title,
                "target_title": None,
                "revision_id": None,
                "exists": False,
                "chars": 0,
                "url": None,
            }
        snapshot = self.snapshot("mg", target_title)
        return {
            "source_language": language,
            "source_title": source_title,
            "target_title": snapshot["title"],
            "revision_id": snapshot["revision_id"],
            "exists": snapshot["revision_id"] is not None,
            "chars": len(snapshot["text"]),
            "url": snapshot["url"],
        }

    def country_titles(self) -> list[str]:
        """List direct mainspace members of mgwiki's fixed country category."""
        import pywikibot

        category = pywikibot.Category(self.site("mg"), COUNTRY_CATEGORY)
        pages = category.articles(namespaces=0, recurse=False)
        return [page.title() for page in pages if int(page.namespace()) == 0]

    def bot_contributions(self, limit: int, continuation: dict[str, str]) -> dict[str, Any]:
        """Read Bot-Jagwar's newest mgwiki edits across all namespaces, never write."""
        if type(limit) is not int or not 1 <= limit <= 250:
            raise GuardError("Contribution request needs a limit of 1..250.")
        if (
            not isinstance(continuation, dict)
            or set(continuation) - {"continue", "uccontinue"}
            or any(not isinstance(value, str) or not value for value in continuation.values())
        ):
            raise GuardError("Invalid contribution continuation; no request sent.")
        return (
            self.site("mg")
            .simple_request(
                action="query",
                list="usercontribs",
                ucuser=ACCOUNT,
                ucdir="older",
                uclimit=limit,
                ucprop="ids|title|timestamp",
                formatversion=2,
                **continuation,
            )
            .submit()
        )

    def link_targets(self, language: str, titles: list[str]) -> dict[str, Any]:
        """Bounded read-only langlink batch; namespace/topic verification remains explicit."""
        if not isinstance(titles, list) or not 1 <= len(titles) <= 50:
            raise GuardError("Langlink batch needs 1..50 mainspace titles.")
        titles = [title(value) for value in titles]
        data = (
            self.site(language)
            .simple_request(
                action="query",
                titles="|".join(titles),
                prop="langlinks",
                lllang="mg",
                lllimit="max",
                formatversion=2,
            )
            .submit()
        )
        pages = data.get("query", {}).get("pages", [])
        if not isinstance(pages, list) or any(page.get("ns") != 0 for page in pages):
            raise GuardError("Langlink batch contains non-mainspace/invalid pages.")
        return {"language": language, "response": data}  # Evidence only; never follow URLs.

    def file_metadata(self, filename: str) -> dict[str, Any]:
        """Query availability/license metadata via mgwiki only; never fetch file resources."""
        filename = title(filename)
        data = (
            self.site("mg")
            .simple_request(
                action="query",
                titles="File:" + filename,
                prop="imageinfo",
                iiprop="url|timestamp|sha1|extmetadata",
                formatversion=2,
            )
            .submit()
        )
        pages = data.get("query", {}).get("pages", [])
        if not isinstance(pages, list) or any(page.get("ns") != 6 for page in pages):
            raise GuardError("File metadata namespace invalid.")
        return data

    def template_metadata(self, titles: list[str]) -> dict[str, Any]:
        """Pin local namespace-10 revision bodies; existence is not parameter support."""
        if (
            not isinstance(titles, list)
            or not 1 <= len(titles) <= 50
            or any(not isinstance(value, str) for value in titles)
        ):
            raise GuardError("Template batch needs 1..50 explicit namespace-10 titles.")
        canonical = {}
        for value in titles:
            value = title(value)
            if not value.casefold().startswith(("template:", "endrika:")):
                raise GuardError("Template metadata requires an explicit template namespace.")
            page = self.page("mg", value)
            if int(page.namespace()) != 10:
                raise GuardError("Template metadata requires namespace 10.")
            canonical[value] = page.title()
        data = (
            self.site("mg")
            .simple_request(
                action="query",
                titles="|".join(canonical.values()),
                prop="revisions",
                rvprop="ids|timestamp|sha1|content",
                rvslots="main",
                # Default: current revision per title. rvlimit selects history
                # mode, invalid for batches and paginated even for one title.
                formatversion=2,
            )
            .submit()
        )
        pages = data.get("query", {}).get("pages", [])
        if (
            any(key in data for key in ("continue", "error", "errors", "warnings"))
            or not isinstance(pages, list)
            or not pages
            or any(not isinstance(page, dict) or page.get("ns") != 10 for page in pages)
        ):
            raise GuardError("Incomplete/invalid template revision metadata.")
        for page in pages:
            if not page.get("missing"):
                revisions = page.get("revisions", [])
                if (
                    len(revisions) != 1
                    or type(revisions[0].get("revid")) is not int
                    or not isinstance(
                        revisions[0].get("slots", {}).get("main", {}).get("content"), str
                    )
                ):
                    raise GuardError("Template revision content unavailable; do not infer support.")
        return {
            "language": "mg",
            "requested_to_canonical": canonical,
            "response": data,
            "limits": "Pinned revision bodies only; transitive module/template contracts, "
            "parameter semantics and category/render behavior need review.",
        }

    def expand_template(self, language: str, page_title: str, text: str) -> dict[str, Any]:
        """Expand one coordinator-selected pinned call; no file/resource requests."""
        page_title = title(page_title)
        if not isinstance(text, str) or not text.strip() or len(text.encode()) > 65_536:
            raise GuardError("Template expansion needs a bounded pinned call.")
        data = (
            self.site(language)
            .simple_request(
                action="expandtemplates",
                title=page_title,
                text=text,
                prop="wikitext",
                formatversion=2,
            )
            .submit()
        )
        if any(
            key in data for key in ("continue", "error", "errors", "warnings")
        ) or not isinstance(data.get("expandtemplates", {}).get("wikitext"), str):
            raise GuardError("Incomplete template expansion; retain unresolved mapping.")
        return data

    def category_metadata(self, titles: list[str]) -> dict[str, Any]:
        """Verify category naming/namespace via mgwiki metadata, never edit categories."""
        if not isinstance(titles, list) or not 1 <= len(titles) <= 50:
            raise GuardError("Category batch needs 1..50 titles.")
        canonical = {}
        for value in titles:
            value = title(value)
            page = self.page("mg", value)
            if int(page.namespace()) != 14:
                raise GuardError("Category metadata requires namespace 14.")
            canonical[value] = page.title()
        data = (
            self.site("mg")
            .simple_request(
                action="query",
                titles="|".join(canonical.values()),
                prop="categoryinfo",
                formatversion=2,
            )
            .submit()
        )
        if any(page.get("ns") != 14 for page in data.get("query", {}).get("pages", [])):
            raise GuardError("Category metadata namespace changed.")
        return {"language": "mg", "requested_to_canonical": canonical, "response": data}

    def render(self, destination: str, text: str) -> str:
        """Parse a sandbox draft on mgwiki without saving it."""
        from .rendering import rendering_report

        if not destination.startswith(PREFIX) or destination != sandbox_title(
            destination[len(PREFIX) :]
        ):
            raise GuardError("Preview requires the exact permitted sandbox title.")
        data = (
            self.site("mg")
            .simple_request(
                action="parse",
                title=destination,
                text=text,
                contentmodel="wikitext",
                prop="text|categories|langlinks",
                formatversion=2,
                disablelimitreport=True,
            )
            .submit()["parse"]
        )
        html = data["text"]
        if isinstance(html, dict):
            html = html["*"]
        if data.get("langlinks"):
            raise GuardError("Rendered sandbox has language-link side effects.")
        if not rendering_report(html)["valid"]:
            raise GuardError("MediaWiki preview contains a parser/citation error.")
        return html

    def save(self, destination: str, text: str, base: dict[str, Any], summary: str) -> None:
        """Save only Bot-Jagwar's sandbox with server-side creation/revision guards."""
        site = self.site("mg")
        if (
            site.code != "mg"
            or site.family.name != "wikipedia"
            or site.hostname() != "mg.wikipedia.org"
        ):
            raise GuardError("Writable site is not mg.wikipedia.org.")
        site.login()
        if site.user() != ACCOUNT:
            raise GuardError(f"Authenticated account must be {ACCOUNT}.")
        if not destination.startswith(PREFIX) or destination != sandbox_title(
            destination[len(PREFIX) :]
        ):
            raise GuardError("Write is outside the fixed sandbox prefix.")
        page = self.page("mg", destination)
        if int(page.namespace()) != 2 or page.title(with_ns=False) != destination.split(":", 1)[1]:
            raise GuardError("Resolved write target is not the exact permitted sandbox.")
        # Recheck immediately before save. The server-side guards close the remaining race.
        assert_snapshot(base, sandbox_snapshot(self, destination, base.get("replace", False)))
        guards: dict[str, Any] = {"createonly": True}
        if base["revision_id"] is not None:
            guards = {
                "baserevid": base["revision_id"],
                "basetimestamp": base["timestamp"],
                "nocreate": True,
                "recreate": False,
            }
        page.text = text
        page.save(
            summary=summary,
            minor=False,
            notminor=True,
            bot=False,
            force=False,
            asynchronous=False,
            apply_cosmetic_changes=False,
            quiet=True,
            watch="nochange",
            **guards,
        )


def assert_snapshot(expected: dict[str, Any], actual: dict[str, Any]) -> None:
    """Reject stale revisions, changed content, canonical titles, or identities."""
    for key in ("language", "title", "revision_id", "sha256"):
        if expected[key] != actual[key]:
            raise GuardError(
                f"Snapshot changed ({key}): {expected['title']}; reinitialize and merge.",
            )


BUDGET_GATES = ("lead_coverage", "section_priority", "retained_claim_citations", "no_duplicates")
SIZE_OPTIONS = ("max_size_increase", "max_total_size", "min_total_size", "target_total_size")


def character_budget(state: dict[str, Any], text: str) -> dict[str, Any]:
    """Use the same adjusted counts and pinned language list as the progress report."""
    from .sample_score import DEFAULT_SAMPLE, article_size, load_sample

    limits = state.get("character_limits")
    aliases = {"max_growth": "max_size_increase", "max_chars": "max_total_size"}
    if not isinstance(limits, dict) or not limits:
        raise GuardError("Missing character limits.")
    canonical = {aliases.get(k, k): v for k, v in limits.items()}
    if len(canonical) != len(limits) or not canonical.keys() <= set(SIZE_OPTIONS):
        raise GuardError("Invalid or duplicate character limits.")
    limits = canonical
    if any(type(n) is not int or n < 0 for n in limits.values()):
        raise GuardError("Character limits must be nonnegative integers.")
    existing = state["existing"]
    languages = set(load_sample(DEFAULT_SAMPLE)["interwiki_languages"])
    baseline = article_size(existing["text"], languages)
    size = article_size(text, languages)
    if min(baseline, size) < 0:
        raise GuardError("Negative adjusted size; review article markup.")
    caps = {}
    if "max_size_increase" in limits:
        caps["max_size_increase"] = baseline + limits["max_size_increase"]
    if "max_total_size" in limits:
        caps["max_total_size"] = limits["max_total_size"]
    cap = min(caps.values(), default=None)
    target = limits.get("target_total_size")
    minimum = limits.get("min_total_size")
    goal = target if target is not None else (minimum if not caps else None)
    fits = cap is None or size <= cap
    conflicts = [
        k
        for k in ("min_total_size", "target_total_size")
        if k in limits and cap is not None and limits[k] > cap
    ]
    if target is not None and minimum is not None and target < minimum:
        conflicts.append("target_below_minimum")
    return {
        **limits,
        "baseline_revision": existing["revision_id"],
        "baseline_chars": baseline,
        "draft_chars": size,
        "growth": size - baseline,
        "original_size": baseline,
        "final_size": size,
        "character_increase": size - baseline,
        "effective_cap": cap,
        "remaining": None if cap is None else cap - size,
        "fits": fits,
        "compliance": {
            key: size <= caps[key] if key in caps else size >= n for key, n in limits.items()
        },
        "target_remaining": None if target is None else target - size,
        "conflicts": conflicts,
        "stop_expansion": (cap is not None and size >= cap) or (goal is not None and size >= goal),
    }


def sandbox_snapshot(wiki: Wiki, destination: str, replace: bool) -> dict[str, Any]:
    """Keep raw redirect reads scoped to the pinned replacement destination."""
    if replace:
        return wiki.snapshot("mg", destination, sandbox=True, raw_sandbox=True)
    return wiki.snapshot("mg", destination, sandbox=True)


def draft_base(state: dict[str, Any]) -> dict[str, Any]:
    sandbox = state["sandbox"]
    if sandbox.get("replace") or sandbox["revision_id"] is None:
        return state["existing"]
    return sandbox


def require_translation_language(language: str) -> None:
    """Limit translation jobs without restricting dictionary or historical reads."""
    if language not in TRANSLATION_LANGUAGES:
        raise GuardError("Translation source must be English (en), French (fr) or Spanish (es).")


def initialize(
    wiki: Wiki,
    job: Path,
    source_language: str,
    source_title: str,
    article_title: str,
    existing_title: str | None = None,
    *,
    replace_sandbox: bool = False,
    max_growth: int | None = None,
    max_chars: int | None = None,
    max_size_increase: int | None = None,
    max_total_size: int | None = None,
    min_total_size: int | None = None,
    target_total_size: int | None = None,
) -> dict[str, Any]:
    """Pin source, mainspace, and sandbox evidence without writing any remote page."""
    job = job_path(job)
    if job.exists():
        raise GuardError("Job already exists; choose a new directory to preserve evidence.")
    require_translation_language(source_language)
    source_title, article_title = title(source_title), title(article_title)
    destination = sandbox_title(article_title)
    if replace_sandbox and os.getenv("MGWIKI_BACKLOG_JOB"):
        raise GuardError("Sandbox replacement is unavailable for backlog jobs.")
    limits = {
        key: value
        for key, value in (
            ("max_growth", max_growth),
            ("max_chars", max_chars),
            ("max_size_increase", max_size_increase),
            ("max_total_size", max_total_size),
            ("min_total_size", min_total_size),
            ("target_total_size", target_total_size),
        )
        if value is not None
    }
    source = (wiki.budget_source if limits else wiki.snapshot)(source_language, source_title)
    if source["revision_id"] is None:
        raise GuardError("Source article does not exist.")
    if replace_sandbox:
        if existing_title is not None and title(existing_title) != article_title:
            raise GuardError("Sandbox replacement requires the same published article title.")
        existing_title = article_title
    existing_title = (
        title(existing_title)
        if existing_title
        else wiki.existing_title(
            source_language,
            source_title,
            article_title,
        )
    )
    existing = wiki.snapshot("mg", existing_title)
    if replace_sandbox and existing["revision_id"] is None:
        raise GuardError("Sandbox replacement requires a published article.")
    sandbox = sandbox_snapshot(wiki, destination, replace_sandbox)
    if replace_sandbox:
        sandbox = {**sandbox, "replace": True}
    state = {
        "schema": 1,
        "created_at": now(),
        "destination": destination,
        "source": source,
        "existing": existing,
        "sandbox": sandbox,
    }
    candidate = infobox_candidate(source["text"], existing["text"], article_title=article_title)
    if candidate:
        state["infobox_candidate"] = candidate
    if limits:
        state["character_limits"] = limits
        character_budget(state, existing["text"])
    job.mkdir(parents=True, exist_ok=False)
    write_json(job / "job.json", state)
    for name in ("source", "existing", "sandbox"):
        (job / f"{name}.wiki").write_bytes(state[name]["text"].encode("utf-8"))
    initial = draft_base(state)["text"]
    (job / "draft.wiki").write_bytes(initial.encode("utf-8"))
    (job / "notes.wiki").write_text("# Edition notes\n", encoding="utf-8")
    (job / "source-issues.md").write_text(
        "# Source issues\n\nNone recorded. Review pending.\n",
        encoding="utf-8",
    )
    write_json(job / "review.json", dict.fromkeys(GATES + (BUDGET_GATES if limits else ()), False))
    write_json(job / "vocabulary.json", [])
    return state


ARTIFACTS = ("job.json", "draft.wiki", "review.json", "notes.wiki", "vocabulary.json")
OPTIONAL_ARTIFACTS = ("source-issues.md", "editorial-state.json", "translation-memory.json")


def artifact_hashes(job: Path) -> dict[str, str]:
    """Bind every editable proposal input to exact bytes."""
    names = set(ARTIFACTS)
    for path in job.glob("budget-section-*.wiki"):
        if path.is_symlink() or not path.is_file():
            raise GuardError("Invalid budget section evidence.")
        names.add(path.name)
    if (job / "budget-outline.json").exists():
        if (job / "budget-outline.json").is_symlink():
            raise GuardError("Invalid budget outline evidence.")
        names.add("budget-outline.json")
    names.update(name for name in OPTIONAL_ARTIFACTS if (job / name).exists())
    pinned = {}
    if (job / "editorial-state.json").exists():
        editorial = read_json(job / "editorial-state.json")
        if (
            not isinstance(editorial, dict)
            or not isinstance(editorial.get("review_evidence"), dict)
            or not isinstance(editorial.get("sections"), list)
            or not isinstance(editorial.get("issues"), list)
        ):
            raise GuardError("Invalid editorial evidence snapshot.")
        mappings = [editorial["review_evidence"]]
        mappings.extend(section.get("hashes", {}) for section in editorial["sections"])
        for issue in editorial["issues"]:
            mappings.extend((issue.get("evidence", {}), issue.get("resolution_evidence", {})))
        for mapping in mappings:
            if not isinstance(mapping, dict):
                raise GuardError("Invalid editorial evidence mapping.")
            for name, expected in mapping.items():
                if (
                    not isinstance(name, str)
                    or not isinstance(expected, str)
                    or name == "editorial-state.json"
                    or name in pinned
                    and pinned[name] != expected
                ):
                    raise GuardError("Conflicting/self-referential editorial evidence.")
                evidence = (job / name).resolve()
                if (
                    not evidence.is_relative_to(job)
                    or not evidence.is_file()
                    or digest(evidence.read_bytes()) != expected
                ):
                    raise GuardError("Editorial evidence changed/missing; review again.")
                pinned[name] = expected
                names.add(name)
    vocabulary = read_json(job / "vocabulary.json")
    if not isinstance(vocabulary, list):
        raise GuardError("Vocabulary memo must be a list.")
    for entry in vocabulary:
        if not isinstance(entry, dict) or not isinstance(entry.get("evidence_files"), list):
            raise GuardError("Vocabulary entries need evidence_files.")
        for name in entry["evidence_files"]:
            if not isinstance(name, str):
                raise GuardError("Invalid vocabulary evidence path.")
            evidence = (job / name).resolve()
            if not evidence.is_relative_to(job) or not evidence.is_file():
                raise GuardError("Vocabulary evidence must be an existing file inside the job.")
            names.add(name)
    return {name: digest((job / name).read_bytes()) for name in sorted(names)}


def check_state(state: dict[str, Any]) -> None:
    """Reject changed job identities before any network or publication operation."""
    destination = state["destination"]
    if not destination.startswith(PREFIX) or destination != sandbox_title(
        destination[len(PREFIX) :]
    ):
        raise GuardError(f"Job destination is outside {ACCOUNT}'s sandbox.")
    if (
        state.get("schema") != 1
        or state["source"]["language"] == "mg"
        or state["source"]["revision_id"] is None
        or state["existing"]["language"] != "mg"
        or state["sandbox"]["language"] != "mg"
        or state["sandbox"]["requested_title"] != destination
    ):
        raise GuardError("Invalid job snapshot identities.")
    if "replace" in state["sandbox"] and (
        state["sandbox"]["replace"] is not True
        or state["existing"]["revision_id"] is None
        or sandbox_title(state["existing"]["requested_title"]) != destination
    ):
        raise GuardError("Invalid published article for sandbox replacement.")
    for name in ("source", "existing", "sandbox"):
        snapshot = state[name]
        if snapshot["sha256"] != digest(snapshot["text"].encode("utf-8")):
            raise GuardError(f"Corrupt {name} snapshot hash.")


def check_live(wiki: Wiki, state: dict[str, Any]) -> None:
    """Ensure all pinned article evidence is still current."""
    for name in ("source", "existing", "sandbox"):
        old = state[name]
        if name == "source" and old.get("scope") == "lead" and "character_limits" in state:
            new = wiki.budget_source(old["language"], old["requested_title"])
        elif name == "sandbox":
            new = sandbox_snapshot(wiki, old["requested_title"], old.get("replace", False))
        else:
            new = wiki.snapshot(old["language"], old["requested_title"])
        assert_snapshot(old, new)


def _artifact_text(job: Path, name: str, expected: dict[str, str] | None = None) -> str:
    """Bind the bytes actually consumed, not only the file observed before/after a read."""
    raw = (job / name).read_bytes()
    if expected is not None and digest(raw) != expected.get(name):
        raise GuardError(f"Captured {name} changed from prepared inputs; prepare again.")
    return raw.decode("utf-8")


def checked_draft(job: Path, *, expected: dict[str, str] | None = None) -> str:
    """Read exact UTF-8 bytes, require all editorial attestations, and lint syntax."""
    text = _artifact_text(job, "draft.wiki", expected)
    review = json.loads(_artifact_text(job, "review.json", expected))
    state = json.loads(_artifact_text(job, "job.json", expected))
    gates = GATES
    if "character_limits" in state:
        report = character_budget(state, text)
        if not report["fits"]:
            raise GuardError(
                f"Character budget exceeded by {-report['remaining']}: "
                f"{report['draft_chars']} > {report['effective_cap']}."
            )
        gates += BUDGET_GATES
    missing = [gate for gate in gates if review.get(gate) is not True]
    if missing:
        raise GuardError("Unreviewed gates: " + ", ".join(missing))
    if "character_limits" in state:
        from .budget import empty_headings

        base = draft_base(state)
        if empty_headings(text) - empty_headings(base["text"]):
            raise GuardError("New empty section; add meaningful content or omit its heading.")
        sections = review.get("translated_sections")
        if (
            not isinstance(sections, list)
            or not sections
            or not all(isinstance(s, str) and s.strip() for s in sections)
        ):
            raise GuardError("Record translated_sections in the budget review.")
        if review.get("lead_status") not in {"complete", "already_covered", "partial"}:
            raise GuardError("Record budget review lead_status.")
        reasons = review.get("quality_conflicts", [])
        if not isinstance(reasons, list) or not all(
            isinstance(s, str) and s.strip() for s in reasons
        ):
            raise GuardError("Invalid quality_conflicts in budget review.")
        if (
            review["lead_status"] == "partial"
            or report["conflicts"]
            or not all(report["compliance"].values())
        ) and not reasons:
            raise GuardError("Explain partial lead or missed size goals in quality_conflicts.")
    errors = lint_wikitext(text)
    if errors:
        raise GuardError(" ".join(errors))
    vocab = json.loads(_artifact_text(job, "vocabulary.json", expected))
    if not isinstance(vocab, list) or any(
        not isinstance(item, dict)
        or item.get("status") not in {"verified", "descriptive"}
        or not item.get("evidence_files")
        or not item.get("source_sense")
        or not item.get("chosen_expression")
        or not item.get("malagasy_definition")
        for item in vocab
    ):
        raise GuardError("Vocabulary memo contains unresolved or invalid entries.")
    notes = _artifact_text(job, "notes.wiki", expected)
    if len(notes.strip().splitlines()) < 2:
        raise GuardError("Record section coverage and review evidence in notes.wiki.")
    candidate = state.get("infobox_candidate")
    if candidate and not uses_candidate(text, candidate):
        if not re.search(rf"(?im)^{re.escape(candidate)}:[ \t]*\S", notes):
            raise GuardError(
                f"Check Endrika:{candidate} directly. If unsuitable, record "
                f"'{candidate}: <evidence and reason>' in notes.wiki."
            )
    return text


def prepare(wiki: Wiki, job: Path) -> dict[str, Any]:
    """Create a rendered, diffable proposal; never save a remote page."""
    job = job_path(job)
    if (job / "receipt.json").exists():
        raise GuardError("Job has a save attempt; reconcile it and use a fresh job.")
    before = artifact_hashes(job)
    state = json.loads(_artifact_text(job, "job.json", before))
    require_translation_language(state["source"]["language"])
    check_state(state)
    text = checked_draft(job, expected=before)
    check_live(wiki, state)
    html = wiki.render(state["destination"], text)
    (job / "preview.html").write_bytes(html.encode("utf-8"))
    changes = "".join(
        difflib.unified_diff(
            state["sandbox"]["text"].splitlines(keepends=True),
            text.splitlines(keepends=True),
            fromfile=state["destination"] + " (pinned)",
            tofile=state["destination"] + " (proposed)",
        )
    )
    (job / "changes.diff").write_bytes(changes.encode("utf-8"))
    summary = "Dika amin' ny teny malagasy: " + state["source"]["url"]
    if state["existing"]["revision_id"]:
        summary += "; nampidirina ny " + state["existing"]["url"]
    if len(summary.encode("utf-8")) > 500:
        raise GuardError("Attribution summary exceeds 500 bytes.")
    after = artifact_hashes(job)
    if before != after:
        raise GuardError("Job inputs changed during preparation.")
    proposal = {
        "schema": 1,
        "prepared_at": now(),
        "destination": state["destination"],
        "artifacts": after,
        "preview_sha256": digest(html.encode("utf-8")),
        "diff_sha256": digest(changes.encode("utf-8")),
        "summary": summary,
        "source_url": state["source"]["url"],
    }
    proposal["digest"] = digest(json_bytes(proposal))
    write_json(job / "proposal.json", proposal)
    return proposal


def publish(wiki: Wiki, job: Path, approval: str | None = None) -> dict[str, Any]:
    """Autonomously save an exact prepared proposal once, retaining every integrity gate."""
    job = job_path(job)
    proposal = read_json(job / "proposal.json")
    body = {key: value for key, value in proposal.items() if key != "digest"}
    if (
        approval is not None
        and approval != proposal["digest"]
        or digest(json_bytes(body)) != proposal["digest"]
    ):
        raise GuardError("Approval/digest must match the complete, unmodified proposal.")
    if artifact_hashes(job) != proposal["artifacts"]:
        raise GuardError("Draft or evidence changed after preparation; prepare again.")
    for name, key in (("preview.html", "preview_sha256"), ("changes.diff", "diff_sha256")):
        if digest((job / name).read_bytes()) != proposal[key]:
            raise GuardError("Review artifact changed after preparation.")
    state = json.loads(_artifact_text(job, "job.json", proposal["artifacts"]))
    require_translation_language(state["source"]["language"])
    check_state(state)
    if state["destination"] != proposal["destination"]:
        raise GuardError("Proposal destination does not match job.")
    text = checked_draft(job, expected=proposal["artifacts"])
    check_live(wiki, state)
    html = wiki.render(state["destination"], text)
    if digest(html.encode("utf-8")) != proposal["preview_sha256"]:
        raise GuardError("Live rendering changed after preparation; prepare and review again.")
    if artifact_hashes(job) != proposal["artifacts"]:
        raise GuardError("Job inputs changed during publication checks.")
    receipt = {
        "status": "unconfirmed",
        "attempted_at": now(),
        "proposal_digest": proposal["digest"],
        "mode": "autonomous" if approval is None else "explicit_digest",
        "destination": state["destination"],
        "source_url": proposal["source_url"],
        "draft_sha256": digest(text.encode("utf-8")),
    }
    # Exclusive receipt creation prevents double submission and blind retry after a timeout.
    try:
        with (job / "receipt.json").open("xb") as stream:
            stream.write(json_bytes(receipt) + b"\n")
    except FileExistsError as exc:
        raise GuardError(
            "A save was already attempted; inspect/reconcile it, never blindly retry.",
        ) from exc
    wiki.save(state["destination"], text, state["sandbox"], proposal["summary"])
    actual = wiki.snapshot("mg", state["destination"], sandbox=True)
    if actual["sha256"] != receipt["draft_sha256"] or actual["revision_id"] is None:
        raise GuardError("Save unconfirmed: read-back differs. Inspect receipt and live sandbox.")
    receipt.update(
        status="confirmed",
        verified_at=now(),
        revision_id=actual["revision_id"],
        url=actual["url"],
    )
    write_json(job / "receipt.json", receipt)
    return receipt
