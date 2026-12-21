"""Offline fixtures for the scheduled progress report."""

from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlencode

import pytest

from mgwiki_editor import network
from mgwiki_editor import progress_report as progress
from mgwiki_editor.core import GuardError, digest, lint_wikitext, read_json

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def popular_text():
    return (ROOT / "popular-articles.wiki").read_text(encoding="utf-8")


def test_meta_fixture_and_all_size_classes(popular_text):
    popular = progress.parse_popular(popular_text)
    assert popular["Q30"][1][0] == ("az", "ABŞ", 623084)
    with pytest.raises(GuardError, match="Incomplete"):
        progress.parse_popular("\n".join(popular_text.splitlines()[:10]))
    articles = [
        {"item": f"Q{i}", "english_excluded": False, "category": "absent"} for i in range(1, 1001)
    ]
    for i, size, category in (
        (30, 2000, "stubs"),
        (60, 20000, "articles"),
        (17, 45000, "longarticles"),
    ):
        articles[i - 1].update(
            category=category, weighted_chars=size, title="Fitiliana", resolved_title=None
        )
    report = {
        "sample_count": 1000,
        "counts": dict(absent=997, stubs=1, articles=1, longarticles=1),
        "score": 14 / 90,
        "english_excluded": 0,
        "retrieval_finished_at": "2026-12-15T21:00:00Z",
        "reference_date": "2026-12-05",
        "mean_article_size": 22333.3,
        "median_article_size": 20000,
        "rank_against_reference": 200,
    }
    text = progress.render_report(
        report,
        articles,
        {
            "revision_id": 31373087,
            "retrieved_at": "2026-12-06T21:00:00Z",
        },
        popular,
    )
    assert text.count('{| class="wikitable sortable"') == 4
    assert (
        '| data-sort-value="2000" | {{formatnum:2000}}\n| [https://az.wikipedia.org/wiki/' in text
    )
    assert "az: {{formatnum:623084}}]" in text
    assert 'data-sort-value="0.16" | {{formatnum:0.16}}' in text
    assert 'data-sort-value="20000.0" | {{formatnum:20000.0}}' in text
    assert 'data-sort-value="8000" | {{formatnum:8000}}' in text
    assert 'data-sort-type="number" | Habe amin' in text
    assert not lint_wikitext(text)


def test_refresh_validates_and_reuses_monthly_cache(popular_text, tmp_path, monkeypatch):
    path = tmp_path / "popular.json"
    monkeypatch.setattr(progress, "now", lambda: "2026-12-06T21:00:00Z")
    monkeypatch.setattr(
        progress,
        "progress_meta_section",
        lambda: {
            "parse": {
                "title": progress.PROGRESS_META_PAGE,
                "revid": 123,
                "wikitext": popular_text,
            }
        },
    )
    value, _ = progress.popular_cache(path, datetime(2026, 12, 6, tzinfo=UTC))
    assert value["revision_id"] == 123

    def failed():
        raise OSError("offline")

    monkeypatch.setattr(progress, "progress_meta_section", failed)
    assert progress.popular_cache(path, datetime(2026, 12, 15, tzinfo=UTC))[0] == value
    assert progress.popular_cache(path, datetime(2027, 1, 6, tzinfo=UTC))[0] == value


def test_publish_confirms_exact_read_back_and_refuses_unconfirmed(tmp_path):
    state = tmp_path / "state.json"
    text = progress.MANAGED + "\n== Ambangovangony ==\nTatitra"
    stored = {"title": progress.DESTINATION, "revision_id": None, "sha256": digest(b"")}

    def save(destination, content, base, summary):
        assert destination == progress.DESTINATION and base == stored
        assert read_json(state)["status"] == "unconfirmed"
        stored.update(revision_id=123, sha256=digest(content.encode()))

    wiki = SimpleNamespace(
        snapshot=lambda *_args, **_kw: stored.copy(),
        save=save,
        render=lambda *args: "<p>Tatitra</p>",
    )
    assert progress.publish_report(wiki, text, tmp_path, state)["status"] == "confirmed"
    assert progress.publish_report(wiki, text, tmp_path, state)["status"] == "unchanged"
    stored["revision_id"] = 124
    with pytest.raises(GuardError, match="changed"):
        progress.publish_report(wiki, text, tmp_path, state)


def test_meta_guard_rejects_non_scoped_requests():
    def unexpected(*args, **kwargs):
        pytest.fail("Unexpected network call")

    send = network.guarded_send(unexpected, None)
    url = network.PROGRESS_META_API + "?" + urlencode(network.PROGRESS_META_PARAMS)
    with pytest.raises(network.NetworkPolicyError, match="approved"):
        send(SimpleNamespace(url=url, method="GET", body=None))
    token = network._progress_meta_read.set(True)
    try:
        for request in (
            SimpleNamespace(url=url, method="POST", body=None),
            SimpleNamespace(url=url + "&section=2", method="GET", body=None),
        ):
            with pytest.raises(network.NetworkPolicyError, match="fixed Meta"):
                send(request)
    finally:
        network._progress_meta_read.reset(token)


def test_unconfirmed_save_does_not_block_local_report(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(progress, "DIRECTORY", tmp_path)
    for name in ("MGWIKI_BROKER_SOCKET", "MGWIKI_CAPABILITY_FILE"):
        monkeypatch.delenv(name, raising=False)
    state = tmp_path / "publication-state.json"
    original = b'{"status":"unconfirmed"}'
    state.write_bytes(original)
    calls = []

    def score(args):
        output = Path(args[args.index("--output") + 1])
        calls.append(output)
        output.mkdir()
        (output / "report.json").write_bytes(b"{}")
        (output / "articles.json").write_bytes(b"[]")

    monkeypatch.setattr(progress, "score_main", score)
    monkeypatch.setattr(progress, "popular_cache", lambda *_: ({}, {}))
    monkeypatch.setattr(progress, "render_report", lambda *_: "Local report")
    monkeypatch.setattr(progress, "Wiki", lambda: pytest.fail("Unexpected publication"))
    with pytest.raises(SystemExit) as exc:
        progress.main(["--publish"])
    assert exc.value.code == 1 and len(calls) == 1
    (candidate,) = tmp_path.glob("*/publication-blocked-*/report.wiki")
    assert candidate.read_text() == "Local report"
    assert str(candidate) in capsys.readouterr().err
    assert state.read_bytes() == original


@pytest.mark.parametrize("outcome", ["applied", "unchanged", "different", "tampered"])
def test_reconcile_requires_exact_live_and_local_evidence(tmp_path, outcome):
    day = tmp_path / "2026-12-18"
    day.mkdir()
    report, preview = b"Report", b"<p>Report</p>"
    state = {
        "destination": progress.DESTINATION,
        "status": "unconfirmed",
        "base_revision_id": 10,
        "sha256": digest(report),
        "preview_sha256": digest(preview),
    }
    state_path = tmp_path / "publication-state.json"
    raw = progress.json.dumps(state).encode()
    state_path.write_bytes(raw)
    receipt = day / "publication.json"
    receipt.write_bytes(raw)
    (day / "report.wiki").write_bytes(b"Changed" if outcome == "tampered" else report)
    (day / "preview.html").write_bytes(preview)
    wiki = SimpleNamespace(
        snapshot=lambda *_args, **_kw: {
            "title": progress.DESTINATION,
            "revision_id": 10 if outcome == "unchanged" else 11,
            "sha256": digest(b"Different" if outcome == "different" else report),
        }
    )
    if outcome == "applied":
        result = progress.reconcile_report(wiki, state_path)
        assert result["status"] == "confirmed" and result["revision_id"] == 11
        assert read_json(state_path) == result
    else:
        with pytest.raises(GuardError):
            progress.reconcile_report(wiki, state_path)
        assert state_path.read_bytes() == raw
    assert receipt.read_bytes() == raw
