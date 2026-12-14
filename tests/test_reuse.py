import json

import pytest

from mgwiki_editor.batching import lookup_batch
from mgwiki_editor.core import GuardError
from mgwiki_editor.knowledge import term_index
from mgwiki_editor.memos import dictionary_index
from mgwiki_editor.usage import session_usage


def test_dictionary_reuse_only_applicable_evidence(tmp_path):
    for word, status in [("One", "found"), ("Two", "pending")]:
        (tmp_path / word).write_text(
            json.dumps(
                dict(
                    word=word, edition="en", status=status, entries=[{}], retrieved_at="2026-01-01"
                )
            )
        )
    index = dictionary_index(tmp_path, ["One", "Two"])
    (tmp_path / "index").write_text(json.dumps(index))
    calls = []

    def lookup(edition, word):
        calls.append(word)
        return {"status": "found"}

    result = lookup_batch(
        "en",
        ["One", "one", "Two"],
        tmp_path,
        tmp_path / "out",
        lookup_fn=lookup,
        reuse_index="index",
    )
    assert calls == ["one", "Two"]
    assert result["results"][0]["file"] == "One"
    (tmp_path / "One").write_bytes((tmp_path / "One").read_bytes() + b" ")
    with pytest.raises(GuardError, match="changed"):
        lookup_batch(
            "en", ["One"], tmp_path, tmp_path / "next", lookup_fn=lookup, reuse_index="index"
        )


def test_memory_snapshot_review_scope_and_invalidation(tmp_path):
    root = tmp_path / "entries"
    root.mkdir()
    query = tmp_path / "terms"
    query.write_text(json.dumps(["Example sentence.", "Example sentences."]))
    for status in ("reviewed", "candidate"):
        entry = dict(
            id=status,
            status=status,
            domain="medicine",
            source_language="en",
            target_language="mg",
            scope="general",
            problem="Problem",
            guidance="Advice",
            example=dict(source="Example sentence.", translation="Ohatra."),
        )
        (root / f"{status}.json").write_text(json.dumps(entry))
    db = tmp_path / "memory.sqlite"
    first = term_index(root, query, "medicine", "en", database=db)
    assert [s["exact"] for s in first["suggestions"]] == [True, False]
    assert term_index(root, query, "medicine", "en", database=db) == first
    assert not term_index(root, query, "medicine", "fr", database=db)["suggestions"]
    (root / "reviewed.json").unlink()
    with pytest.raises(GuardError, match="changed"):
        term_index(root, query, "medicine", "en", database=db)


def test_reported_cost_coverage():
    row = dict(
        id="a",
        cost=1.5,
        phase="retry",
        tokens={"input": 123, "output": 55, "reasoning": 22, "cache": {"read": 300, "write": 0}},
    )
    metrics = session_usage([row], words=500, published=1)["metrics"]
    assert metrics["per_1000_words"]["reported_cost"] == 3
    assert metrics["retry_session_cost"] == metrics["per_published_article"]["reported_cost"] == 1.5
    assert (
        "reported_cost"
        not in session_usage([row, dict(row, id="b", cost=None)], words=1)["metrics"]
    )
