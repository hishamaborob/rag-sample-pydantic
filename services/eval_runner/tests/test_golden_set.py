from pathlib import Path

import pytest
from contracts import EvalCase
from eval_runner.golden_set import load_golden_set, select_cases

GOLDEN_SET_PATH = Path(__file__).resolve().parents[3] / "data" / "golden_set.jsonl"


def _case(case_id: str) -> EvalCase:
    return EvalCase(
        case_id=case_id,
        question="q",
        expected_chunk_ids=["c1"],
        expected_answer="a",
        role="public",
    )


def test_golden_set_has_at_least_50_cases() -> None:
    cases = load_golden_set(GOLDEN_SET_PATH)
    assert len(cases) >= 50


def test_golden_set_case_ids_are_unique() -> None:
    cases = load_golden_set(GOLDEN_SET_PATH)
    case_ids = [c.case_id for c in cases]
    assert len(case_ids) == len(set(case_ids))


def test_golden_set_every_case_has_expected_chunks() -> None:
    cases = load_golden_set(GOLDEN_SET_PATH)
    assert all(case.expected_chunk_ids for case in cases)


def test_golden_set_covers_every_role() -> None:
    cases = load_golden_set(GOLDEN_SET_PATH)
    roles = {case.role for case in cases}
    assert roles == {"public", "employee", "hr", "finance", "engineering"}


def test_select_cases_returns_all_when_no_limit() -> None:
    cases = [_case(str(i)) for i in range(10)]
    assert select_cases(cases, None) == cases


def test_select_cases_returns_all_when_limit_exceeds_count() -> None:
    cases = [_case(str(i)) for i in range(10)]
    assert select_cases(cases, 100) == cases


def test_select_cases_spreads_across_the_full_list() -> None:
    cases = [_case(str(i)) for i in range(100)]
    selected = select_cases(cases, 5)
    assert len(selected) == 5
    # Evenly spread, not just the first 5 — should span a wide index range.
    indices = [int(c.case_id) for c in selected]
    assert indices[0] == 0
    assert indices[-1] >= 80
    assert indices == sorted(indices)


def test_select_cases_rejects_non_positive_limit() -> None:
    cases = [_case("1")]
    with pytest.raises(ValueError, match="positive"):
        select_cases(cases, 0)
