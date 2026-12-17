"""Sentence-window chunker — overlapping windows of N sentences.

Unlike the fixed and structure-aware strategies, windows deliberately
overlap (stride < window_size) so a sentence sitting at a chunk boundary
still appears with its surrounding context in at least one neighboring
chunk — useful when the answer-bearing sentence is short and context-poor
on its own.
"""

from __future__ import annotations

import re

from contracts import ChunkRecord, ChunkStrategy, DocumentRecord

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")


class SentenceWindowChunker:
    strategy_name: ChunkStrategy = "sentence_window"

    def __init__(self, window_size: int = 3, stride: int = 2) -> None:
        if stride > window_size:
            raise ValueError("stride must not exceed window_size")
        self._window_size = window_size
        self._stride = stride

    def chunk(self, document: DocumentRecord, text: str) -> list[ChunkRecord]:
        sentences = _split_sentences(text)
        if not sentences:
            return []

        chunks: list[ChunkRecord] = []
        start = 0
        index = 0
        while start < len(sentences):
            window = sentences[start : start + self._window_size]
            chunk_text = " ".join(window)
            chunks.append(
                ChunkRecord(
                    chunk_id=f"{document.doc_id}-sentwin-{index}",
                    doc_id=document.doc_id,
                    text=chunk_text,
                    chunk_strategy="sentence_window",
                    acl_roles=document.acl_roles,
                    section_path=None,
                    token_count=len(chunk_text.split()),
                )
            )
            if start + self._window_size >= len(sentences):
                break
            start += self._stride
            index += 1
        return chunks


def _split_sentences(text: str) -> list[str]:
    sentences: list[str] = []
    for block in re.split(r"\n{2,}", text):
        block = block.strip()
        if not block:
            continue
        for sentence in _SENTENCE_SPLIT_RE.split(block):
            sentence = sentence.strip()
            if sentence:
                sentences.append(sentence)
    return sentences
