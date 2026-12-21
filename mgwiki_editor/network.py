"""Conservative, process-shared pacing for the harness's approved API transports."""

from __future__ import annotations

import fcntl
import json
import math
import os
import random
import re
import sys
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import parse_qs, unquote, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from . import observations

REQUEST_INTERVAL = 5
NON_MGWIKI_INTERVAL = 10
EDIT_INTERVAL = 10
MAX_GATE_WAIT = 1800
MAX_COOLDOWN_WAIT = 10
WAITER_LEASE = 60
QUEUE_CHECK_INTERVAL = 5

_wiki_source: ContextVar[str | None] = ContextVar("mgwiki_source_language", default=None)


class NetworkPolicyError(RuntimeError):
    """Network use was blocked, deferred, or exhausted its bounded wait budget."""


def select_wiki_source(language: str | None) -> None:
    """Bind transport to the explicitly selected source plus mgwiki; no discovery hosts."""
    if language is not None and not re.fullmatch(r"[a-z]{2,12}(?:-[a-z0-9]{1,12})*", language):
        raise NetworkPolicyError("Invalid source Wikipedia language.")
    _wiki_source.set(language)


@contextmanager
def wiki_source_scope(language: str | None) -> Iterator[None]:
    """Restore the previous source restriction after a bounded operation or offline test."""
    previous = _wiki_source.get()
    select_wiki_source(language)
    try:
        yield
    finally:
        _wiki_source.set(previous)


def report_progress(event: dict[str, Any]) -> None:
    """Report small machine-readable transport events without query text or credentials."""
    print(json.dumps(event, ensure_ascii=True), file=sys.stderr, flush=True)


def retry_after_seconds(value: str, now: float) -> float:
    """Accept Retry-After delta seconds and HTTP dates without shortening server cooldowns."""
    try:
        seconds = float(value)
    except ValueError:
        try:
            date = parsedate_to_datetime(value)
            if date.tzinfo is None:
                date = date.replace(tzinfo=UTC)
            seconds = date.timestamp() - now
        except (ValueError, TypeError, OverflowError):
            return 0
    return max(0, seconds) if math.isfinite(seconds) else 0


class RequestGate:
    """Share read/write pacing and cooldowns between CLI processes using a locked state file."""

    def __init__(
        self,
        path: Path | None = None,
        *,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        jitter: Callable[[float, float], float] = random.uniform,
        report: Callable[[dict[str, Any]], None] = report_progress,
    ) -> None:
        """Configure a gate without opening files, sleeping, or making network requests."""
        state_home = Path(os.getenv("XDG_STATE_HOME", str(Path.home() / ".local/state")))
        self.path = path or state_home / "mgwiki-editor/wikimedia-requests.json"
        self.clock, self.sleep, self.jitter = clock, sleep, jitter
        self.monotonic = monotonic
        self.report = report

    @contextmanager
    def state(self) -> Iterator[dict[str, Any]]:
        """Lock, validate, and durably update the small shared request state."""
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with self.path.open("a+", encoding="utf-8") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            try:
                stream.seek(0)
                raw = stream.read()
                try:
                    state = json.loads(raw) if raw else {}
                except ValueError as exc:
                    raise NetworkPolicyError(
                        "Corrupt request pacing state; no request sent.",
                    ) from exc
                if not isinstance(state, dict) or any(
                    not isinstance(state.get(key, 0), (int, float))
                    or not math.isfinite(state.get(key, 0))
                    or state.get(key, 0) < 0
                    for key in (
                        "next_request",
                        "next_non_mgwiki",
                        "next_write",
                        "failures",
                        "cooldown_until",
                    )
                ):
                    raise NetworkPolicyError("Invalid request pacing state; no request sent.")
                queue = state.get("waiters", [])
                if (
                    not isinstance(queue, list)
                    or any(
                        not isinstance(row, dict)
                        or set(row) != {"id", "expires_at"}
                        or not isinstance(row["id"], str)
                        or not re.fullmatch(r"[0-9a-f]{32}", row["id"])
                        or type(row["expires_at"]) not in {int, float}
                        or not math.isfinite(row["expires_at"])
                        or row["expires_at"] < 0
                        for row in queue
                    )
                    or len({row["id"] for row in queue}) != len(queue)
                ):
                    raise NetworkPolicyError("Invalid request queue; no request sent.")
                yield state
                stream.seek(0)
                stream.truncate()
                json.dump(state, stream, sort_keys=True)
                stream.flush()
                os.fsync(stream.fileno())
            finally:
                fcntl.flock(stream, fcntl.LOCK_UN)

    def wait(self, *, write: bool = False, non_mgwiki: bool = False) -> None:
        """Admit FIFO across jobs, with bounded leases and no relaxed server cooldowns."""
        started = self.monotonic()
        ticket = uuid.uuid4().hex
        try:
            self._wait_turn(ticket, write=write, non_mgwiki=non_mgwiki, started=started)
        finally:
            # Cancellation, overload and budget exhaustion must not strand the next job.
            with self.state() as state:
                if "waiters" in state:
                    state["waiters"] = [row for row in state["waiters"] if row["id"] != ticket]

    def _wait_turn(self, ticket: str, *, write: bool, non_mgwiki: bool, started: float) -> None:
        waited = cooldown_waited = 0.0
        while True:
            with self.state() as state:
                now = self.clock()
                queue = state.setdefault("waiters", [])
                queue[:] = [row for row in queue if row["expires_at"] > now]
                own = next((row for row in queue if row["id"] == ticket), None)
                if own is None:
                    own = {"id": ticket, "expires_at": now + WAITER_LEASE}
                    queue.append(own)
                else:
                    own["expires_at"] = now + WAITER_LEASE
                ready = max(
                    state.get("next_request", 0),
                    state.get("next_non_mgwiki", 0) if non_mgwiki else 0,
                    state.get("next_write", 0) if write else 0,
                    state.get("cooldown_until", 0),
                )
                delay = max(0, ready - now)
                reason = (
                    "server_cooldown"
                    if state.get("cooldown_until", 0) > now
                    else "shared_request_spacing"
                )
                budget = MAX_COOLDOWN_WAIT if reason == "server_cooldown" else MAX_GATE_WAIT
                elapsed = max(waited, self.monotonic() - started)
                if (
                    not delay
                    and queue[0]["id"] == ticket
                    and elapsed <= MAX_GATE_WAIT
                    and cooldown_waited <= MAX_COOLDOWN_WAIT
                ):
                    state["next_request"] = now + REQUEST_INTERVAL
                    if non_mgwiki:
                        state["next_non_mgwiki"] = now + NON_MGWIKI_INTERVAL
                    if write:
                        state["next_write"] = now + EDIT_INTERVAL
                    queue.pop(0)
                    return
                if queue[0]["id"] != ticket:
                    delay = max(delay, QUEUE_CHECK_INTERVAL)
            remaining = MAX_GATE_WAIT - elapsed
            if reason == "server_cooldown" or cooldown_waited > MAX_COOLDOWN_WAIT:
                remaining = min(remaining, MAX_COOLDOWN_WAIT - cooldown_waited)
            if delay > remaining:
                self.report(
                    {
                        "event": "network_deferred",
                        "reason": reason,
                        "retry_in_seconds": round(delay, 1),
                        "waited_seconds": round(elapsed, 1),
                        "budget_seconds": budget,
                    }
                )
                raise NetworkPolicyError(
                    f"Network wait {delay:.1f}s exceeds the {budget}-second gate budget "
                    f"({reason}); task deferred, cooldown preserved. Do not poll or retry now.",
                )
            self.report(
                {
                    "event": "network_wait",
                    "reason": reason,
                    "seconds": round(delay, 1),
                    "waited_seconds": round(elapsed, 1),
                    "budget_seconds": budget,
                }
            )
            # Renew live waiters; an abruptly lost process expires without holding
            # every other article until the full contention budget elapses.
            interval = min(delay, QUEUE_CHECK_INTERVAL)
            before_sleep = self.monotonic()
            self.sleep(interval)
            duration = max(interval, self.monotonic() - before_sleep)
            waited += duration
            if reason == "server_cooldown":
                cooldown_waited += duration

    def backoff(self, retry_after: str = "") -> float:
        """Persist exponential cooldown; three consecutive overloads open a 15-minute circuit."""
        with self.state() as state:
            now = self.clock()
            failures = min(int(state.get("failures", 0)) + 1, 8)
            delay = max(
                30 * 2 ** (failures - 1) + self.jitter(0, 5), retry_after_seconds(retry_after, now)
            )
            if failures >= 3:
                delay = max(delay, 900)
            deadline = max(state.get("next_request", 0), now + delay)
            state.update(failures=failures, next_request=deadline, cooldown_until=deadline)
            return delay

    def defer_until(self, deadline: float) -> None:
        """Extend the existing shared authority; never shorten a cooldown or create a retry loop."""
        if not isinstance(deadline, (float, int)) or not math.isfinite(deadline) or deadline < 0:
            raise NetworkPolicyError("Invalid cooldown deadline.")
        with self.state() as state:
            state["next_request"] = max(state.get("next_request", 0), deadline)
            state["cooldown_until"] = max(state.get("cooldown_until", 0), deadline)

    def success(self) -> None:
        """Reset consecutive failures without cancelling any outstanding shared cooldown."""
        with self.state() as state:
            state["failures"] = 0


PROGRESS_META_PAGE = "List of Wikipedias by sample of articles/Neglected"
PROGRESS_META_API = "https://meta.wikimedia.org/w/api.php"
PROGRESS_META_PARAMS = {
    "action": "parse",
    "page": PROGRESS_META_PAGE,
    "section": "1",
    "prop": "wikitext|revid",
    "format": "json",
    "formatversion": "2",
    "maxlag": "5",
}
_progress_meta_read: ContextVar[bool] = ContextVar("progress_meta_read", default=False)


def progress_meta_section() -> dict:
    """Fetch only the fixed comparison section through the guarded Pywikibot transport."""
    from pywikibot.comms import http

    install_wikimedia_transport()
    token = _progress_meta_read.set(True)
    try:
        response = http.fetch(
            PROGRESS_META_API,
            params=PROGRESS_META_PARAMS,
            headers={
                "User-Agent": "Bot-Jagwar/1.0 (https://mg.wikipedia.org/wiki/Mpikambana:Bot-Jagwar)",
            },
        )
        response.raise_for_status()
        return response.json()
    finally:
        _progress_meta_read.reset(token)


def api_url_allowed(url: str) -> bool:
    """Permit required HTTPS Wikipedia APIs and central-auth APIs, not linked web pages."""
    try:
        parsed = urlsplit(url)
        host = parsed.hostname or ""
        port = parsed.port
    except ValueError:
        return False
    return (
        parsed.scheme == "https"
        and not parsed.username
        and not parsed.password
        and not parsed.fragment
        and port in {None, 443}
        and parsed.path == "/w/api.php"
        and (
            host.endswith(".wikipedia.org")
            or host == "login.wikimedia.org"
            or (host == "meta.wikimedia.org" and _progress_meta_read.get())
        )
    )


def guarded_send(
    send: Callable[..., Any],
    gate: RequestGate,
    *,
    report: Callable[[dict[str, Any]], None] = report_progress,
) -> Callable[..., Any]:
    """Guard actual HTTP attempts, including Pywikibot's own retries, not just CLI calls."""

    def request(prepared: Any, **kwargs: Any) -> Any:
        active_gate = observations.request_gate() or gate
        if not api_url_allowed(prepared.url):
            raise NetworkPolicyError(
                "Only approved Wikimedia API URLs are allowed by this transport.",
            )
        host = urlsplit(prepared.url).hostname
        source = _wiki_source.get()
        allowed_hosts = {"mg.wikipedia.org", "login.wikimedia.org"}
        if source is not None:
            allowed_hosts.add(f"{source}.wikipedia.org")
        if host == "meta.wikimedia.org" and _progress_meta_read.get():
            if (
                prepared.method != "GET"
                or prepared.body
                or parse_qs(urlsplit(prepared.url).query, keep_blank_values=True)
                != {k: [v] for k, v in PROGRESS_META_PARAMS.items()}
            ):
                raise NetworkPolicyError("Only the fixed Meta comparison section read is allowed.")
            allowed_hosts.add(host)
        if host not in allowed_hosts:
            raise NetworkPolicyError(
                "Only the selected source Wikipedia and mgwiki may be queried; "
                "unrelated wiki request blocked before sending."
            )
        parameters = parse_qs(urlsplit(prepared.url).query)
        if prepared.body:
            body = (
                prepared.body.decode("utf-8") if isinstance(prepared.body, bytes) else prepared.body
            )
            body_parameters = parse_qs(body)
            if "action" in parameters and "action" in body_parameters:
                raise NetworkPolicyError("Duplicate API action refused.")
            parameters.update(body_parameters)
        actions = parameters.get("action", [])
        allowed = {
            "query",
            "parse",
            "edit",
            "login",
            "clientlogin",
            "paraminfo",
            "help",
            "expandtemplates",
            "compare",
        }
        if actions and (len(actions) != 1 or actions[0] not in allowed):
            raise NetworkPolicyError("Forbidden/ambiguous API action.")
        if host == "login.wikimedia.org" and (
            actions not in (["query"], ["login"], ["clientlogin"], ["paraminfo"], ["help"])
            or any(
                key in parameters
                for key in ("titles", "pageids", "revids", "prop", "list", "generator")
            )
        ):
            raise NetworkPolicyError(
                "Central login is for authentication only, not article queries."
            )
        write = parameters.get("action") == ["edit"]
        safe_read = bool(
            actions
            and actions[0]
            in {
                "query",
                "parse",
                "paraminfo",
                "help",
                "expandtemplates",
                "compare",
            }
        )
        observations.before(prepared.url, safe_read=safe_read)
        active_gate.wait(
            write=write, non_mgwiki=urlsplit(prepared.url).hostname != "mg.wikipedia.org"
        )
        # Never print titles, request bodies, arbitrary action values, or tokens.
        action = parameters.get("action", [""])[0]
        action = action if action in {"query", "parse", "edit", "login", "clientlogin"} else "api"
        report(
            {
                "event": "wikimedia_request",
                "phase": "start",
                "host": urlsplit(prepared.url).hostname,
                "action": action,
            }
        )
        # Never follow a response redirect, even to a URL named in wiki content.
        kwargs["allow_redirects"] = False
        try:
            response = send(prepared, **kwargs)
        except Exception as exc:
            observations.observe(prepared.url, None, safe_read=safe_read)
            report({"event": "wikimedia_request", "phase": "failed", "action": action})
            if write:
                raise NetworkPolicyError(
                    "Edit transport failed; save is unconfirmed. No automatic resubmission.",
                ) from exc
            raise
        report(
            {
                "event": "wikimedia_request",
                "phase": "response",
                "action": action,
                "status": response.status_code,
            }
        )
        if 300 <= response.status_code < 400:
            observations.observe(prepared.url, response.status_code, safe_read=safe_read)
            raise NetworkPolicyError("API redirect not followed; no external link was opened.")
        error = ""
        if response.status_code == 200:
            try:
                payload = response.json()
                api_error = payload.get("error", {}) if isinstance(payload, dict) else None
                error = (
                    api_error.get("code", "") if isinstance(api_error, dict) else "invalid_error"
                )
                if not isinstance(error, str):
                    error = "invalid_error"
            except ValueError as exc:
                error = "invalid_json"
                if write:
                    raise NetworkPolicyError(
                        "Edit response is not JSON; save unconfirmed. No automatic resubmission.",
                    ) from exc
        observations.observe(
            prepared.url,
            response.status_code,
            safe_read=safe_read,
            valid_success=response.status_code == 200 and not error,
            retry_after=response.headers.get("Retry-After", ""),
        )
        if response.status_code in {429, 503} or error in {"maxlag", "ratelimited"}:
            delay = active_gate.backoff(response.headers.get("Retry-After", ""))
            raise NetworkPolicyError(
                f"Wikimedia overloaded ({error or response.status_code}); "
                f"shared cooldown {delay:.0f}s. No automatic resubmission.",
            )
        if 500 <= response.status_code <= 599:
            now = active_gate.clock()
            active_gate.defer_until(
                now
                + max(
                    15,
                    retry_after_seconds(response.headers.get("Retry-After", ""), now),
                )
            )
            raise NetworkPolicyError(
                f"Wikimedia HTTP {response.status_code}; cooldown retained. "
                "No automatic resubmission.",
            )
        if write and (response.status_code >= 400 or error):
            raise NetworkPolicyError(
                f"Edit returned {error or response.status_code}; no automatic resubmission.",
            )
        if response.status_code == 200:
            active_gate.success()
        return response

    return request


def no_interactive_input(*args: Any, **kwargs: Any) -> str:
    """Fail closed instead of asking for passwords, captcha, or other terminal input."""
    raise NetworkPolicyError("Interactive input disabled; retain draft and report blocked state.")


def install_wikimedia_transport() -> None:
    """Install idempotent pacing before Site creation can contact Wikimedia."""
    import pywikibot
    from pywikibot import config
    from pywikibot.comms import http
    from pywikibot.exceptions import FatalServerError
    from urllib3.util.retry import Retry

    config.maxlag = 5
    # Native retry waits can silently add 30/60/... seconds per failed call.
    # Fail the command instead; persisted cooldowns govern later attempts.
    config.max_retries = 0
    config.retry_wait = max(config.retry_wait, 30)
    config.retry_max = max(config.retry_wait, min(config.retry_max, 300))
    config.socket_timeout = (10, 30)
    config.solve_captcha = False
    for name in ("input", "input_choice", "input_list_choice", "input_yn"):
        setattr(pywikibot, name, no_interactive_input)
    # Hidden adapter retries would occur underneath the paced send boundary.
    for adapter in getattr(http.session, "adapters", {}).values():
        adapter.max_retries = Retry(total=0, connect=0, read=False, redirect=0, status=0)
    if not getattr(http.session, "_mgwiki_guard", False):
        guarded = guarded_send(http.session.send, RequestGate())

        def send_without_replay(prepared: Any, **kwargs: Any) -> Any:
            try:
                return guarded(prepared, **kwargs)
            except Exception as exc:
                # Pywikibot retries arbitrary Exception instances, but not this
                # documented fatal transport exception. Never replay an edit.
                reason = (
                    str(exc)
                    if isinstance(exc, NetworkPolicyError)
                    else "Transport/policy observation failed. No automatic resubmission."
                )
                raise FatalServerError(reason) from exc

        http.session.send = send_without_replay
        http.session._mgwiki_guard = True
    # The shared transport gate is the sole normal pacing authority. Native
    # delays are process-multiplied and can add minutes of duplicate sleeping.
    # Set these only after the guarded transport is installed successfully.
    config.minthrottle = 0
    config.maxthrottle = 0
    config.put_throttle = 0


class NoRedirect(HTTPRedirectHandler):
    """Keep dictionary responses from navigating to external URLs."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        """Reject redirect traversal rather than opening another URL."""
        if args and getattr(args[0], "full_url", None):
            observations.observe(args[0].full_url, args[2], dictionary=True)
        raise NetworkPolicyError("Dictionary redirect not followed.")


def dictionary_word(value: str) -> str:
    """Validate lookup identity; reject path-routing tricks, never call another endpoint."""
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > 250
        or any(ord(c) < 32 for c in value)
    ):
        raise NetworkPolicyError("Invalid dictionary word.")
    decoded = value.strip()
    for _ in range(20):
        if decoded in {".", ".."} or "/" in decoded or "\\" in decoded:
            raise NetworkPolicyError("Dictionary path-like term unsafe; use descriptive fallback.")
        following = unquote(decoded)
        if following == decoded:
            return value.strip()
        decoded = following
    raise NetworkPolicyError("Excessive term encoding; no request sent.")


def dictionary_open(request: Request, *, timeout: int) -> Any:
    """Pace real dictionary calls too; they can trigger upstream Wikimedia reads."""
    parsed = urlsplit(request.full_url)
    if (
        request.get_method() != "GET"
        or request.data is not None
        or parsed.query
        or parsed.fragment
        or parsed.username
        or parsed.password
        or parsed.scheme not in {"http", "https"}
        or not re.fullmatch(r"/wiktionary-pages/(?:en|mg)/[^/]+", parsed.path)
    ):
        raise NetworkPolicyError("Only credential-free read-only dictionary GET lookup allowed.")
    dictionary_word(unquote(parsed.path.rsplit("/", 1)[1]))
    gate = observations.request_gate() or RequestGate()
    observations.before(request.full_url, safe_read=True, dictionary=True)
    gate.wait()
    # No proxy discovery: the explicitly configured LAN dictionary is the only origin.
    try:
        response = build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=timeout)
    except HTTPError as exc:
        if exc.code not in {404, 502}:
            observations.observe(
                request.full_url,
                exc.code,
                dictionary=True,
                retry_after=exc.headers.get("Retry-After", ""),
            )
        if 500 <= exc.code <= 599 and exc.code not in {502, 503}:
            now = gate.clock()
            delay = max(15, retry_after_seconds(exc.headers.get("Retry-After", ""), now))
            gate.defer_until(now + delay)
        if exc.code in {429, 503}:
            delay = gate.backoff(exc.headers.get("Retry-After", ""))
            raise NetworkPolicyError(
                f"Dictionary overloaded ({exc.code}); shared cooldown {delay:.0f}s. Stop.",
            ) from exc
        if exc.code == 404:
            # A normal dictionary miss is not another overload in the failure streak.
            gate.success()
        raise
    try:
        gate.success()  # Reset only the streak; outstanding shared cooldowns stay intact.
    except Exception:
        response.close()
        raise
    return response
