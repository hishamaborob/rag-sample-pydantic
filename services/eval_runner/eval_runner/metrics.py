"""Retrieval quality metrics: Recall@K and Mean Reciprocal Rank (MRR).

Both take the ranked list of chunk_ids actually retrieved and the set of
chunk_ids the golden case expects to see — pure functions, no I/O, so
they're trivially unit-testable without Docker or a model.
"""

from __future__ import annotations


def recall_at_k(retrieved_chunk_ids: list[str], expected_chunk_ids: list[str]) -> float:
    """Fraction of expected chunks that appear anywhere in the retrieved list."""
    if not expected_chunk_ids:
        raise ValueError("expected_chunk_ids must be non-empty")
    expected = set(expected_chunk_ids)
    hits = len(expected & set(retrieved_chunk_ids))
    return hits / len(expected)


def reciprocal_rank(retrieved_chunk_ids: list[str], expected_chunk_ids: list[str]) -> float:
    """1/rank of the first expected chunk found (1-indexed); 0.0 if none appear."""
    if not expected_chunk_ids:
        raise ValueError("expected_chunk_ids must be non-empty")
    expected = set(expected_chunk_ids)
    for rank, chunk_id in enumerate(retrieved_chunk_ids, start=1):
        if chunk_id in expected:
            return 1.0 / rank
    return 0.0


def mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None
