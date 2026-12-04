"""Minimal Markdown frontmatter reader.

Reads the flat ``key: value`` part of a YAML frontmatter block. That covers what a
cover needs (title, draft, lang) without pulling in a YAML dependency. Nested keys,
lists and multi-line values are ignored on purpose.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

_BLOCK_RE = re.compile(r"\A(?:﻿)?---\r?\n(.*?)\r?\n---\s*(?:\r?\n|\Z)", re.S)
_LINE_RE = re.compile(r"^([A-Za-z_][\w-]*):[ \t]*(.*)$")
_TRUE = {"true", "yes", "on"}


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] == '"':
        try:
            return json.loads(value)
        except ValueError:
            return value[1:-1]
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    # strip trailing YAML comment from an unquoted value
    return re.sub(r"\s+#.*$", "", value)


def parse(text: str) -> dict[str, str]:
    """Return top-level scalar keys of the frontmatter block (empty dict if none)."""
    match = _BLOCK_RE.match(text)
    if not match:
        return {}
    out: dict[str, str] = {}
    for line in match.group(1).splitlines():
        m = _LINE_RE.match(line)
        if m and m.group(2) and not m.group(2).startswith(("|", ">")):
            out[m.group(1)] = _unquote(m.group(2))
    return out


def is_true(value: str | None) -> bool:
    return (value or "").strip().lower() in _TRUE


def read(path: Path) -> dict[str, str]:
    return parse(path.read_text(encoding="utf-8"))
