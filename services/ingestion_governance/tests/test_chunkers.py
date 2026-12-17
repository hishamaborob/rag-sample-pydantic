from datetime import UTC, datetime

from contracts import DocumentRecord
from ingestion_governance.chunkers import (
    FixedSizeChunker,
    SentenceWindowChunker,
    StructureAwareChunker,
)

DOCUMENT = DocumentRecord(
    doc_id="doc-pto",
    source_path="hr/pto_policy_2026_final.md",
    content_hash="hash",
    acl_roles=["employee", "hr"],
    status="active",
    updated_at=datetime(2026, 1, 1, tzinfo=UTC),
)

SAMPLE_TEXT = """# Paid Time Off (PTO) Policy

Intro paragraph about the policy. It applies to everyone.

## Eligibility

All full-time employees are eligible. Part-time employees accrue pro-rata.

## Accrual Rates

Accrual depends on tenure.

### Full-Time Employees

| Tenure | Rate |
|--------|------|
| 0-2y   | 1.25 |
| 2-5y   | 1.67 |

### Part-Time Employees

| Hours | Rate |
|-------|------|
| 15-29 | 0.75 |
"""


def test_structure_aware_chunker_tags_nested_section_paths() -> None:
    chunks = StructureAwareChunker().chunk(DOCUMENT, SAMPLE_TEXT)
    paths = {c.section_path for c in chunks}

    assert "Paid Time Off (PTO) Policy > Accrual Rates > Full-Time Employees" in paths
    assert "Paid Time Off (PTO) Policy > Accrual Rates > Part-Time Employees" in paths
    assert all(c.chunk_strategy == "structure_aware" for c in chunks)


def test_structure_aware_chunker_keeps_tables_intact() -> None:
    chunks = StructureAwareChunker().chunk(DOCUMENT, SAMPLE_TEXT)
    full_time_chunk = next(
        c for c in chunks if c.section_path and c.section_path.endswith("Full-Time Employees")
    )
    assert "| 0-2y   | 1.25 |" in full_time_chunk.text
    assert "| 2-5y   | 1.67 |" in full_time_chunk.text


def test_fixed_chunker_ignores_structure_and_has_no_section_path() -> None:
    chunks = FixedSizeChunker(chunk_size_tokens=12, overlap_tokens=3).chunk(DOCUMENT, SAMPLE_TEXT)
    assert all(c.section_path is None for c in chunks)
    assert all(c.chunk_strategy == "fixed" for c in chunks)
    assert len(chunks) > 1


def test_fixed_chunker_windows_overlap() -> None:
    chunker = FixedSizeChunker(chunk_size_tokens=10, overlap_tokens=4)
    chunks = chunker.chunk(DOCUMENT, SAMPLE_TEXT)
    first_tail = chunks[0].text.split()[-4:]
    second_head = chunks[1].text.split()[:4]
    assert first_tail == second_head


def test_sentence_window_chunker_windows_overlap_by_stride() -> None:
    # window_size=3, stride=2 => consecutive windows share exactly 1 sentence
    chunker = SentenceWindowChunker(window_size=3, stride=2)
    chunks = chunker.chunk(DOCUMENT, SAMPLE_TEXT)
    assert all(c.chunk_strategy == "sentence_window" for c in chunks)
    assert len(chunks) > 1

    from ingestion_governance.chunkers.sentence_window import _split_sentences

    all_sentences = _split_sentences(SAMPLE_TEXT)
    first_window = all_sentences[0:3]
    second_window = all_sentences[2:5]
    assert chunks[0].text == " ".join(first_window)
    assert chunks[1].text == " ".join(second_window)
    assert first_window[-1] == second_window[0]


def test_three_strategies_produce_different_chunk_counts_on_same_input() -> None:
    fixed_chunker = FixedSizeChunker(chunk_size_tokens=15, overlap_tokens=3)
    fixed_chunks = fixed_chunker.chunk(DOCUMENT, SAMPLE_TEXT)
    structure_chunks = StructureAwareChunker().chunk(DOCUMENT, SAMPLE_TEXT)
    window_chunks = SentenceWindowChunker(window_size=2, stride=1).chunk(DOCUMENT, SAMPLE_TEXT)

    counts = {len(fixed_chunks), len(structure_chunks), len(window_chunks)}
    assert len(counts) > 1, "expected the three chunking strategies to disagree on chunk count"
