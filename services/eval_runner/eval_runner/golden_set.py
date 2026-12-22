"""Loads data/golden_set.jsonl — one EvalCase per line."""

from __future__ import annotations

from pathlib import Path

from contracts import EvalCase


def load_golden_set(path: Path) -> list[EvalCase]:
    cases = []
    with path.open() as f:
        for line in f:
            line = line.strip()
            if line:
                cases.append(EvalCase.model_validate_json(line))
    return cases


def select_cases(cases: list[EvalCase], limit: int | None) -> list[EvalCase]:
    """Evenly-spaced subset of `cases`, for fast local runs.

    Deliberately not just `cases[:limit]`: the golden set is grouped by
    document (`data/golden_set.jsonl`'s first ~14 rows are all engineering,
    for instance), so the first N would all share a document/role instead
    of spanning the corpus. Striding across the full list keeps a small
    `--limit` representative.
    """
    if limit is None or limit >= len(cases):
        return cases
    if limit <= 0:
        raise ValueError("limit must be positive")
    stride = len(cases) / limit
    return [cases[int(i * stride)] for i in range(limit)]
