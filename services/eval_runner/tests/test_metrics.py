import pytest
from eval_runner.metrics import mean, recall_at_k, reciprocal_rank


def test_recall_at_k_full_hit() -> None:
    assert recall_at_k(["a", "b", "c"], ["a"]) == 1.0


def test_recall_at_k_partial_hit_across_multiple_expected() -> None:
    assert recall_at_k(["a", "x", "y"], ["a", "b"]) == 0.5


def test_recall_at_k_miss() -> None:
    assert recall_at_k(["x", "y"], ["a"]) == 0.0


def test_recall_at_k_rejects_empty_expected() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        recall_at_k(["a"], [])


def test_reciprocal_rank_first_position() -> None:
    assert reciprocal_rank(["a", "b"], ["a"]) == 1.0


def test_reciprocal_rank_third_position() -> None:
    assert reciprocal_rank(["x", "y", "a"], ["a"]) == pytest.approx(1 / 3)


def test_reciprocal_rank_no_match() -> None:
    assert reciprocal_rank(["x", "y"], ["a"]) == 0.0


def test_reciprocal_rank_takes_earliest_of_multiple_expected() -> None:
    assert reciprocal_rank(["x", "a", "b"], ["a", "b"]) == 0.5


def test_mean_of_empty_list_is_none() -> None:
    assert mean([]) is None


def test_mean_of_values() -> None:
    assert mean([1.0, 0.5, 0.0]) == pytest.approx(0.5)
