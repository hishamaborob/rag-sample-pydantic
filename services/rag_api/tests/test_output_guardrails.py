from contracts import AccessContext, ChunkRecord, RetrievedChunk
from rag_api.guardrails.output_guardrails import ACL_VIOLATION_FLAG, filter_acl_violations


def _retrieved(chunk_id: str, acl_roles: list[str]) -> RetrievedChunk:
    return RetrievedChunk(
        chunk=ChunkRecord(
            chunk_id=chunk_id,
            doc_id=chunk_id,
            text="text",
            chunk_strategy="fixed",
            acl_roles=acl_roles,  # type: ignore[arg-type]
            token_count=1,
        ),
        dense_score=1.0,
    )


def test_allows_chunks_matching_caller_role() -> None:
    access = AccessContext(user_id="u1", role="engineering")
    chunks = [_retrieved("c1", ["engineering"]), _retrieved("c2", ["public"])]

    allowed, flag = filter_acl_violations(access, chunks)

    assert [c.chunk.chunk_id for c in allowed] == ["c1", "c2"]
    assert flag is None


def test_strips_and_flags_a_chunk_outside_the_callers_role() -> None:
    # Simulates retrieval-side ACL enforcement failing somehow — this guardrail
    # is the last line of defense, so it must catch what shouldn't have been
    # retrieved in the first place.
    access = AccessContext(user_id="u1", role="finance")
    chunks = [_retrieved("c1", ["finance"]), _retrieved("leaked", ["engineering"])]

    allowed, flag = filter_acl_violations(access, chunks)

    assert [c.chunk.chunk_id for c in allowed] == ["c1"]
    assert flag == ACL_VIOLATION_FLAG


def test_empty_input_is_a_no_op() -> None:
    access = AccessContext(user_id="u1", role="public")
    allowed, flag = filter_acl_violations(access, [])
    assert allowed == []
    assert flag is None
