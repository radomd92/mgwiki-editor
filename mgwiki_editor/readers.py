"""Lossless, bounded local text views; raw source evidence stays unchanged."""

from __future__ import annotations

import json

from .core import GuardError


def _json(value: str | dict) -> str:
    """Keep Unicode text readable without physical non-LF record separators."""
    return (
        json.dumps(value, ensure_ascii=False)
        .replace("\x85", r"\u0085")
        .replace("\u2028", r"\u2028")
        .replace("\u2029", r"\u2029")
    )


def lossless_reader(text: str, chunk_chars: int = 600, *, pack_lines: bool = False) -> bytes:
    """Emit JSONL whose decoded text fields reconstruct exact UTF-8 input.

    Offsets count Unicode characters, not bytes. Escaped text per record is
    bounded, including quotes, controls and backslashes; labels add small overhead.
    CRLF, trailing whitespace and missing terminal newline remain exact. In
    packed mode, line and offset locate the start of each multi-line record.
    """
    if type(chunk_chars) is not int or not 80 <= chunk_chars <= 1200:
        raise GuardError("Reader chunk size must be 80..1200 characters.")
    rows = []
    offset = 0
    packed_size = 0
    for line_number, line in enumerate(text.splitlines(keepends=True), 1):
        # Coalesce complete short lines only. Keep long-line chunks separate.
        if len(line) <= chunk_chars and (width := len(_json(line)) - 2) <= chunk_chars:
            if pack_lines and packed_size and packed_size + width <= chunk_chars:
                rows[-1]["text"] += line
                packed_size += width
            else:
                rows.append({"line": line_number, "offset": offset, "text": line})
                packed_size = width
            offset += len(line)
            continue
        packed_size = 0
        start, size = 0, 0
        for end, char in enumerate(line):
            escaped_size = len(_json(char)) - 2
            if size + escaped_size > chunk_chars:
                rows.append(
                    {"line": line_number, "offset": offset + start, "text": line[start:end]}
                )
                start, size = end, 0
            size += escaped_size
        if start < len(line):
            rows.append({"line": line_number, "offset": offset + start, "text": line[start:]})
        offset += len(line)
    return ("".join(_json(row) + "\n" for row in rows)).encode("utf-8")
