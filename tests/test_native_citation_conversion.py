"""Offline Juice citation conversion must never emit archive-copy material."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import mwparserfromhell as mw

ROOT = Path(__file__).resolve().parents[1]


def load_converter():
    """Load the standalone helper without making scripts an import package."""
    spec = importlib.util.spec_from_file_location(
        "juice_native_refs", ROOT / "scripts/juice_native_refs.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_native_citation_drops_archive_url_date_and_label() -> None:
    module = load_converter()
    template = mw.parse(
        "{{cite web|title=Original|url=https://example.org|access-date=2020-01-02|"
        "archive-url=https://web.archive.org/x|archive-date=2020-01-01}}"
    ).filter_templates()[0]
    rendered = module.native_citation(template)
    assert "https://example.org" in rendered
    assert "web.archive.org" not in rendered
    assert "Tahiry" not in rendered
    assert "Notsidihina tamin" in rendered


def test_webarchive_template_is_removed_without_leaving_archive_link() -> None:
    module = load_converter()
    ref = mw.parse(
        "<ref>{{cite web|title=Original|url=https://example.org}}"
        "{{webarchive|url=https://web.archive.org/x|date=2020-01-01}}</ref>"
    ).filter_tags()[0]
    changes: list[dict[str, str]] = []
    module.convert_ref(ref, changes)
    converted = str(ref)
    assert "https://example.org" in converted
    assert "web.archive.org" not in converted
    assert "Tahiry" not in converted
    assert changes
