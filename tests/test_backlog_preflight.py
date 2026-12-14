"""Offline cron preflight: no network or publication."""

import json
from types import SimpleNamespace

import pytest

from mgwiki_editor.backlog import clean_before_audit, preflight
from mgwiki_editor.core import GuardError


class Fake:
    def __init__(self):
        self.source = {
            "ns": 0,
            "title": "Resolved",
            "pageprops": {"wikibase_item": "Q1"},
            "langlinks": [{"lang": "mg", "title": "Rano"}],
        }
        self.sandbox = {"ns": 2, "title": "Mpikambana:Bot-Jagwar/Rano", "missing": True}
        self.history = []

    def site(self, lang):
        def request(**args):
            if lang == "en":
                assert args["lllang"] == "mg" and args["redirects"] == 1
                query = {"pages": [self.source], "redirects": [{"from": "A", "to": "Resolved"}]}
            elif args["prop"] == "info":
                assert lang == "mg" and "redirects" not in args
                query = {"pages": [{"ns": 0, "title": "Rano"}, self.sandbox]}
            else:
                assert lang == "mg" and args["rvuser"] == "Bot-Jagwar"
                query = {"pages": [{"title": args["titles"], "revisions": self.history}]}
            return SimpleNamespace(submit=lambda: {"query": query})

        return SimpleNamespace(simple_request=request)

    def snapshot(self, lang, name):
        return {"text": "abc"}


def test_redirect_requires_same_item():
    wiki = Fake()
    assert preflight(wiki, "en", "A", "Q1")["source_title"] == "Resolved"
    with pytest.raises(GuardError):
        preflight(wiki, "en", "A", "Q2")
    wiki.source["pageprops"]["disambiguation"] = ""
    with pytest.raises(GuardError):
        preflight(wiki, "en", "A", "Q1")


def test_sandbox_redirect_and_history_do_not_require_size_threshold():
    wiki = Fake()
    wiki.sandbox = {"ns": 2, "title": wiki.sandbox["title"], "redirect": True, "lastrevid": 45}
    assert preflight(wiki, "en", "A", "Q1")["finished"] == "sandbox-redirect"
    wiki.sandbox.pop("redirect")
    wiki.history = [{"revid": 42, "user": "Bot-Jagwar", "comment": "format"}]
    assert "finished" not in preflight(wiki, "en", "A", "Q1")
    wiki.history[0]["comment"] = (
        "Dika amin' ny teny malagasy: https://en.wikipedia.org/w/index.php?oldid=123"
    )
    assert preflight(wiki, "en", "A", "Q1")["evidence"] == 42


def test_draft_cleanup_is_pre_review_only(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    job = tmp_path / "runs" / "trial"
    job.mkdir(parents=True)
    (job / "job.json").write_bytes(b"{}")
    (job / "review.json").write_bytes(json.dumps({"meaning": False}).encode())
    draft = job / "draft.wiki"
    draft.write_bytes(b"a\nb  \r\n")
    assert clean_before_audit(job) and draft.read_bytes() == b"a\nb  "
    assert not clean_before_audit(job)
    draft.write_bytes(b"frozen\n")
    for name in ("receipt.json", "proposal.json", "review.json"):
        (job / name).write_bytes(b'{"meaning":true}')
        with pytest.raises(GuardError):
            clean_before_audit(job)
        assert draft.read_bytes() == b"frozen\n"
        (job / name).unlink()
