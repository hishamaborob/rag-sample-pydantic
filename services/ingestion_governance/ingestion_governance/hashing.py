"""Content hashing for incremental, hash-diff ingestion."""

from __future__ import annotations

import hashlib


def compute_content_hash(raw_bytes: bytes) -> str:
    return hashlib.sha256(raw_bytes).hexdigest()
