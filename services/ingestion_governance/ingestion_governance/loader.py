"""Loads raw Markdown files with a YAML front-matter header.

Front matter lives between the first two `---` lines; everything after the
second `---` is the document body handed to chunkers.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

_FRONT_MATTER_DELIMITER = "---"


@dataclass(frozen=True)
class RawDocument:
    relative_path: str
    raw_bytes: bytes
    front_matter: dict[str, Any]
    body: str


def load_documents(root: Path) -> list[RawDocument]:
    return [load_document(path, root) for path in sorted(root.rglob("*.md"))]


def load_document(path: Path, root: Path) -> RawDocument:
    raw_bytes = path.read_bytes()
    text = raw_bytes.decode("utf-8")
    front_matter, body = _split_front_matter(text)
    return RawDocument(
        relative_path=path.relative_to(root).as_posix(),
        raw_bytes=raw_bytes,
        front_matter=front_matter,
        body=body,
    )


def _split_front_matter(text: str) -> tuple[dict[str, Any], str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != _FRONT_MATTER_DELIMITER:
        return {}, text
    for i in range(1, len(lines)):
        if lines[i].strip() == _FRONT_MATTER_DELIMITER:
            front_matter = yaml.safe_load("\n".join(lines[1:i])) or {}
            body = "\n".join(lines[i + 1 :]).lstrip("\n")
            return front_matter, body
    return {}, text
