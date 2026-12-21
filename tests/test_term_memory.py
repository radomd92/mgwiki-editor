import json

import pytest

from mgwiki_editor import term_memory as tm
from mgwiki_editor.core import GuardError, digest


def test_local_memory(tmp_path, capsys):
    row = dict(
        source_language="fr",
        source_term="champ",
        chosen_expression="saha",
        domain="physics",
        source_sense="field",
        status="descriptive",
    )
    rows = [
        row,
        dict(row, source_sense="region"),
        dict(row, status="unresolved"),
        dict(row, chosen_expression="champ"),
        dict(row, chosen_expression="hidden"),
        dict(row, chosen_expression="sah"),
        dict(row, domain=""),
    ]
    raw = json.dumps(rows).encode()
    for name in ["a", "b"]:
        job = tmp_path / name
        job.mkdir()
        (job / "vocabulary.json").write_bytes(raw)
        (job / "draft.wiki").write_bytes(b"[[Saha]] [[hidden|label]] <ref>hidden</ref>")
    db = tmp_path / "memory.sqlite"
    assert tm.build(tmp_path, db)["indexed"] == 4
    with pytest.raises(GuardError):
        tm.build(tmp_path, db)
    assert not tm.lookup(db, ["champ"], "en")
    assert not tm.lookup(db, ["' OR 1=1 --"])
    args = ["--db", str(db)]
    tm.main([*args, "CHAMP", "--domain", "phys", "--limit", "1"])
    _, first, more = capsys.readouterr().out.splitlines()
    assert more == "more: --offset 1"
    assert json.loads(first) == ["fr", "champ", "saha", "physics", "field", "descriptive", 1, 2]
    tm.main([*args, "--ref", "1"])
    ref = json.loads(capsys.readouterr().out)
    assert ref["position"] == 0 and ref["name"] == "a" and ref["memo_sha"] == digest(raw)
    assert (job / "vocabulary.json").read_bytes() == raw
