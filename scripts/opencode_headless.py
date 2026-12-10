#!/usr/bin/env python3
"""Run OpenCode V2 from Python with an explicit model, variant and skill.

Requires Python 3.10+, requests, and an installed/configured OpenCode V2 CLI.
Install the Python dependency with: python -m pip install requests

Example:
    python scripts/opencode_headless.py --project /path/to/project \
        --provider openai --model gpt-6.1-sol --variant high \
        --skill python-review --prompt 'Review the ingestion code for bugs.'

To reuse a running V2 server, pass --server http://127.0.0.1:4096 and set
OPENCODE_PASSWORD to that server's password. The project path must then be
an absolute path on the server.

The client creates a fresh session per task. It attaches skills through the
API, detects pending approvals/questions, and checks execution outcome.
It does not change global permissions or automatically approve requests.
Session completion is not a guarantee of application-level task correctness.
Detached/background jobs are outside this single-session example's scope.

API checked against the official documentation on 2026-12-07:
https://opencode.ai/docs/openapi.json
https://opencode.ai/docs/cli/web/
https://opencode.ai/docs/skills/
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Any, Iterator

import requests


class OpenCode:
    def __init__(self, base_url: str, password: str):
        self.base_url = base_url.rstrip("/")
        self.http = requests.Session()
        self.http.auth = ("opencode", password)
        # This example connects directly; HTTP_PROXY/.netrc are not consulted.
        self.http.trust_env = False

    def close(self) -> None:
        self.http.close()

    def request(self, method: str, path: str, *, timeout=30, **kwargs) -> Any:
        response = self.http.request(
            method, self.base_url + path, timeout=timeout, **kwargs
        )
        if not response.ok:
            raise RuntimeError(
                f"{method} {path}: HTTP {response.status_code}\n"
                f"{response.text[:4000]}"
            )
        return response.json() if response.content else None

    def run(
        self,
        *,
        project: str,
        prompt: str,
        provider: str,
        model: str,
        variant: str | None = None,
        skill: str,
        agent: str = "build",
        timeout: float = 1800,
    ) -> dict[str, Any]:
        """Run one fresh foreground session; return its ID and final reply.

        `project` is an absolute server-side directory. `skill` is a registered
        skill ID, not its display name. Tool permissions come from OpenCode.
        The timeout covers execution after prompt admission; individual API
        calls also have a finite timeout.
        """
        if timeout <= 0:
            raise ValueError("timeout must be positive")
        catalog = self.request(
            "GET", "/api/skill", params={"location[directory]": project}
        )["data"]
        available = {item["id"] for item in catalog}
        if skill not in available:
            raise ValueError(
                f"Unknown skill {skill!r}. Available IDs: {sorted(available)}"
            )

        selected_model = {"providerID": provider, "id": model}
        if variant:
            selected_model["variant"] = variant
        session = self.request(
            "POST",
            "/api/session",
            json={
                "title": "Python headless task",
                "location": {"directory": project},
                "agent": agent,
                "model": selected_model,
            },
        )["data"]
        session_id = session["id"]
        path = f"/api/session/{session_id}"

        try:
            self.request(
                "POST",
                path + "/prompt",
                json={
                    "text": prompt,
                    "skills": [{"id": skill}],
                    "resume": True,
                },
            )
            deadline = time.monotonic() + timeout
            while True:
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"Session {session_id} exceeded {timeout}s")

                # Surface requests for human input instead of waiting forever.
                for resource in ("permission", "form"):
                    pending = self.request("GET", path + "/" + resource)["data"]
                    if pending:
                        raise RuntimeError(
                            f"Session {session_id} needs {resource} input: "
                            + json.dumps(pending, ensure_ascii=False)
                        )

                active = self.request("GET", "/api/session/active")["data"]
                state = self.request("GET", path)["data"]
                if session_id not in active and state.get("outcome"):
                    break
                time.sleep(1)

            if state["outcome"] != "succeeded":
                idle = self.request(
                    "GET", path + "/message",
                    params={"order": "desc", "type": "idle", "limit": 1},
                )["data"]
                raise RuntimeError(
                    f"Session {session_id}: {state['outcome']}; "
                    + json.dumps(idle, ensure_ascii=False)
                )

            messages = self.request(
                "GET", path + "/message",
                params={"order": "desc", "type": "assistant", "limit": 1},
            )["data"]
            if not messages:
                raise RuntimeError(f"Session {session_id} produced no assistant reply")
            reply = messages[0]
            if reply.get("error"):
                raise RuntimeError(json.dumps(reply["error"], ensure_ascii=False))
            return {
                "session_id": session_id,
                "model": reply["model"],
                "finish": reply.get("finish"),
                "text": "\n".join(
                    part["text"] for part in reply["content"]
                    if part["type"] == "text"
                ),
            }
        except BaseException:
            # A local Python exception/timeout does not itself cancel the agent.
            # Stop this session, without deleting its transcript or retrying it.
            with suppress(Exception):
                self.request(
                    "POST", path + "/interrupt",
                    params={"resume": "false"}, timeout=5,
                )
            raise


@contextmanager
def local_opencode(
    project: str | Path, *, executable: str = "opencode", startup_timeout: float = 60
) -> Iterator[OpenCode]:
    """Start a local V2 server and stop that process on context exit.

    Configuration and session storage remain OpenCode's normal persistent data.
    """
    directory = Path(project).expanduser().resolve(strict=True)
    if not directory.is_dir():
        raise NotADirectoryError(directory)
    binary = shutil.which(executable)
    if binary is None:
        raise FileNotFoundError(f"OpenCode executable not found: {executable}")

    # Select an available loopback port. If it is taken during startup, fail;
    # the fresh password prevents accidentally using an unrelated server.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    password = secrets.token_urlsafe(32)
    env = os.environ.copy()
    env["OPENCODE_PASSWORD"] = password
    env["PWD"] = str(directory)
    client = OpenCode(f"http://127.0.0.1:{port}", password)

    with tempfile.TemporaryFile() as logs:
        process = subprocess.Popen(
            [binary, "serve", "--hostname", "127.0.0.1", "--port", str(port)],
            cwd=directory, env=env, stdin=subprocess.DEVNULL,
            stdout=logs, stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + startup_timeout
            while True:
                if process.poll() is not None:
                    logs.seek(0)
                    detail = logs.read().decode("utf-8", errors="replace")
                    raise RuntimeError(
                        "OpenCode exited during startup:\n"
                        + detail.replace(password, "<redacted>")[-6000:]
                    )
                if time.monotonic() >= deadline:
                    raise TimeoutError("OpenCode did not become ready")
                try:
                    client.request("GET", "/api/info", timeout=1)
                    break
                except (requests.ConnectionError, requests.Timeout):
                    time.sleep(0.25)
            yield client
        finally:
            client.close()
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True)
    parser.add_argument("--provider", required=True)
    parser.add_argument("--model", required=True, help="Model ID, without provider/")
    parser.add_argument("--variant")
    parser.add_argument("--skill", required=True)
    parser.add_argument("--agent", default="build")
    parser.add_argument("--timeout", type=float, default=1800)
    parser.add_argument("--server", help="Reuse an existing OpenCode V2 server")
    parser.add_argument("--executable", default="opencode")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--prompt")
    source.add_argument("--prompt-file", type=Path)
    args = parser.parse_args()
    prompt = args.prompt if args.prompt is not None else args.prompt_file.read_text(encoding="utf-8")
    project = args.project if args.server else str(Path(args.project).expanduser().resolve())
    options = dict(
        project=project, prompt=prompt, provider=args.provider, model=args.model,
        variant=args.variant, skill=args.skill, agent=args.agent, timeout=args.timeout,
    )
    if args.server:
        password = os.environ.get("OPENCODE_PASSWORD")
        if not password:
            parser.error("Set OPENCODE_PASSWORD to the existing server's password")
        client = OpenCode(args.server, password)
        try:
            result = client.run(**options)
        finally:
            client.close()
    else:
        with local_opencode(project, executable=args.executable) as client:
            result = client.run(**options)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, requests.RequestException) as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)
