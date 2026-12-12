#!/usr/bin/env python3
"""Read-only Malagasy sample scoring; see docs/sample-score.md."""

import sys
from pathlib import Path


def main() -> int:
    """Support direct execution from an uninstalled checkout."""
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from mgwiki_editor.sample_score import main as score_main

    return score_main()

if __name__ == "__main__":
    raise SystemExit(main())
