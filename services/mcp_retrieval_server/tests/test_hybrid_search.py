from contracts import AccessContext, ChunkRecord, RetrievedChunk
from mcp_retrieval_server.retrieval.hybrid_search import HybridSearchEngine

ACCESS = AccessContext(user_id="u1", role="engineering")


def _chunk(chunk_id: str, text: str = "text") -> ChunkRecord:
    return ChunkRecord(
        chunk_id=chunk_id,
        doc_id=chunk_id.split("-")[0],
        text=text,
        chunk_strategy="fixed",
        acl_roles=["engineering"],
        token_count=1,
    )


def _retrieved(chunk_id: str, dense_score: float, text: str = "text") -> RetrievedChunk:
    return RetrievedChunk(chunk=_chunk(chunk_id, text), dense_score=dense_score)


async def test_merges_results_across_sub_queries_keeping_best_score(
    ScriptedVectorStore, FakeEmbeddingProvider, FakeSparseEmbeddingProvider
) -> None:
    store = ScriptedVectorStore(
        responses=[
            [_retrieved("doc1-a", dense_score=0.5), _retrieved("doc2-a", dense_score=0.9)],
            [_retrieved("doc1-a", dense_score=0.8), _retrieved("doc3-a", dense_score=0.4)],
        ]
    )
    engine = HybridSearchEngine(
        vector_store=store,
        embedding_provider=FakeEmbeddingProvider(),
        sparse_embedding_provider=FakeSparseEmbeddingProvider(),
        reranker=None,
    )

    sub_queries = ["sub query one", "sub query two"]
    results = await engine.search(sub_queries, ACCESS, top_k=10, use_hybrid=True)
    scores_by_id = {r.chunk.chunk_id: r.dense_score for r in results}

    assert scores_by_id == {"doc1-a": 0.8, "doc2-a": 0.9, "doc3-a": 0.4}


async def test_truncates_to_top_k_after_merge(
    ScriptedVectorStore, FakeEmbeddingProvider, FakeSparseEmbeddingProvider
) -> None:
    store = ScriptedVectorStore(
        responses=[[_retrieved(f"doc{i}-a", dense_score=float(i)) for i in range(5)]]
    )
    engine = HybridSearchEngine(
        vector_store=store,
        embedding_provider=FakeEmbeddingProvider(),
        sparse_embedding_provider=FakeSparseEmbeddingProvider(),
        reranker=None,
    )

    results = await engine.search(["q"], ACCESS, top_k=2, use_hybrid=True)
    assert len(results) == 2
    assert [r.dense_score for r in results] == [4.0, 3.0]


async def test_use_hybrid_false_skips_sparse_embedding(
    ScriptedVectorStore, FakeEmbeddingProvider, FakeSparseEmbeddingProvider
) -> None:
    store = ScriptedVectorStore(responses=[[]])
    engine = HybridSearchEngine(
        vector_store=store,
        embedding_provider=FakeEmbeddingProvider(),
        sparse_embedding_provider=FakeSparseEmbeddingProvider(),
        reranker=None,
    )

    await engine.search(["q"], ACCESS, top_k=5, use_hybrid=False)
    assert store.calls[0]["sparse_vector"] is None


async def test_reranker_is_applied_to_merged_results_against_primary_query(
    ScriptedVectorStore, FakeEmbeddingProvider, FakeSparseEmbeddingProvider
) -> None:
    store = ScriptedVectorStore(responses=[[_retrieved("doc1-a", dense_score=0.1)]])

    class ReverseReranker:
        def rerank(self, query: str, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
            self.seen_query = query
            return [c.model_copy(update={"rerank_score": 99.0}) for c in chunks]

    reranker = ReverseReranker()
    engine = HybridSearchEngine(
        vector_store=store,
        embedding_provider=FakeEmbeddingProvider(),
        sparse_embedding_provider=FakeSparseEmbeddingProvider(),
        reranker=reranker,
    )

    results = await engine.search(["primary query"], ACCESS, top_k=5, use_hybrid=True)
    assert reranker.seen_query == "primary query"
    assert results[0].rerank_score == 99.0


async def test_retrieval_and_rerank_have_their_own_spans(
    ScriptedVectorStore, FakeEmbeddingProvider, FakeSparseEmbeddingProvider, record_spans
) -> None:
    class PassThroughReranker:
        def rerank(self, query: str, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
            return chunks

    engine = HybridSearchEngine(
        vector_store=ScriptedVectorStore(responses=[[_retrieved("doc1-a", dense_score=0.1)]]),
        embedding_provider=FakeEmbeddingProvider(),
        sparse_embedding_provider=FakeSparseEmbeddingProvider(),
        reranker=PassThroughReranker(),
    )
    spans = record_spans()

    await engine.search(["q"], ACCESS, top_k=5, use_hybrid=True)

    assert [(s.name, s.attributes["candidates"]) for s in spans()] == [
        ("retrieval", 1),
        ("rerank", 1),
    ]
