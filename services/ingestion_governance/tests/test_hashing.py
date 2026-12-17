from ingestion_governance.hashing import compute_content_hash


def test_hash_is_deterministic() -> None:
    assert compute_content_hash(b"hello") == compute_content_hash(b"hello")


def test_hash_differs_on_content_change() -> None:
    assert compute_content_hash(b"hello") != compute_content_hash(b"hello!")
