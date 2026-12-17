"""Chunker interface — pluggable fixed / structure-aware / sentence-window strategies."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from .models import ChunkRecord, ChunkStrategy, DocumentRecord


@runtime_checkable
class Chunker(Protocol):
    """Splits a document's raw text into ChunkRecords under one strategy."""

    strategy_name: ChunkStrategy

    def chunk(self, document: DocumentRecord, text: str) -> list[ChunkRecord]: ...
