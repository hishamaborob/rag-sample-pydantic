"""Fixed-size chunker — a sliding window over whitespace-tokenized words.

The simplest baseline: ignores markdown structure entirely, so a table or a
heading can end up split mid-row. That blindness is the point of comparison
against the structure-aware chunker in docs/01-phase1-data-governance.md.
"""

from __future__ import annotations

from contracts import ChunkRecord, ChunkStrategy, DocumentRecord


class FixedSizeChunker:
    strategy_name: ChunkStrategy = "fixed"

    def __init__(self, chunk_size_tokens: int = 200, overlap_tokens: int = 40) -> None:
        if overlap_tokens >= chunk_size_tokens:
            raise ValueError("overlap_tokens must be smaller than chunk_size_tokens")
        self._chunk_size = chunk_size_tokens
        self._step = chunk_size_tokens - overlap_tokens

    def chunk(self, document: DocumentRecord, text: str) -> list[ChunkRecord]:
        words = text.split()
        if not words:
            return []

        chunks: list[ChunkRecord] = []
        start = 0
        index = 0
        while start < len(words):
            window = words[start : start + self._chunk_size]
            chunks.append(
                ChunkRecord(
                    chunk_id=f"{document.doc_id}-fixed-{index}",
                    doc_id=document.doc_id,
                    text=" ".join(window),
                    chunk_strategy="fixed",
                    acl_roles=document.acl_roles,
                    section_path=None,
                    token_count=len(window),
                )
            )
            if start + self._chunk_size >= len(words):
                break
            start += self._step
            index += 1
        return chunks
