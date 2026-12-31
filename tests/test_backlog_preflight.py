"""Offline cron preflight: no network or publication."""

import json
from types import SimpleNamespace

import pytest

from mgwiki_editor.backlog import clean_before_audit, preflight
from mgwiki_editor.core import GuardError


@pytest.mark.parametrize("language", ["pt", "de", "mg", "ja"])
def test_unsupported_source_rejected_before_requests(language):
    with pytest.raises(GuardError, match="Translation source"):
        preflight(None, language, "Alpha", "Q1")


class Fake:
    def __init__(self):
        self.source = {
            "ns": 0,
            "title": "Resolved",
            "pageprops": {"wikibase_item": "Q1"},
            "langlinks": [{"lang": "mg", "title": "Rano"}],
        }
        self.redirects = [{"from": "A", "to": "Resolved"}]
        self.main = {"ns": 0, "title": "Rano", "pageprops": {"wikibase_item": "Q1"}}
        self.sandbox = {"ns": 2, "title": "Mpikambana:Bot-Jagwar/Rano", "missing": True}
        self.history = []
        self.text = "abc"

    def site(self, lang):
        def request(**args):
            if lang == "en":
                assert args["lllang"] == "mg" and args["redirects"] == 1
                query = {"pages": [self.source], "redirects": self.redirects}
            elif args["prop"] == "info|pageprops":
                assert lang == "mg" and "redirects" not in args
                assert args["ppprop"] == "wikibase_item"
                query = {"pages": [self.main, self.sandbox]}
            else:
                assert lang == "mg" and args["rvuser"] == "Bot-Jagwar"
                query = {"pages": [{"title": args["titles"], "revisions": self.history}]}
            return SimpleNamespace(submit=lambda: {"query": query})

        return SimpleNamespace(simple_request=request)

    def snapshot(self, lang, name):
        assert (lang, name) == ("mg", self.main["title"])
        return {"text": self.text}


def test_preflight_returns_item_ids_and_wikitext_character_count():
    wiki = Fake()
    wiki.text = "ô" * 30_001
    result = preflight(wiki, "en", "A", "Q1")
    assert result["exists"]
    assert result["source_qid"] == result["target_qid"] == "Q1"
    assert result["chars"] == 30_001

    del wiki.main["pageprops"]
    assert preflight(wiki, "en", "A", "Q1")["target_qid"] is None


def test_redirect_tracks_queue_and_final_article_separately():
    wiki = Fake()
    wiki.source.update(title="Visual impairment", pageprops={"wikibase_item": "Q737460"})
    wiki.redirects = [{"from": "Blindness", "to": "Visual impairment"}]
    result = preflight(wiki, "en", "Blindness", "Q10874")
    assert result["qid"] == "Q10874"
    assert result["source_qid"] == "Q737460"
    assert result["source_title"] == "Visual impairment"
    wiki.redirects = []
    with pytest.raises(GuardError):
        preflight(wiki, "en", "Visual impairment", "Q10874")


def test_only_connected_local_redirects_to_articles():
    wiki = Fake()
    wiki.redirects.insert(0, {"from": "Alias", "to": "A"})
    wiki.redirects[-1]["tofragment"] = "Section"
    assert preflight(wiki, "en", "Alias", "Q2")["source_title"] == "Resolved"
    with pytest.raises(GuardError):
        preflight(wiki, "en", "A", "Q2")
    wiki.redirects.pop(0)
    wiki.redirects[0]["tointerwiki"] = "fr"
    with pytest.raises(GuardError):
        preflight(wiki, "en", "A", "Q2")
    del wiki.redirects[0]["tointerwiki"]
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
