from ingestion_governance.auditor import DuplicateAuditor
from ingestion_governance.chunkers import FixedSizeChunker
from ingestion_governance.loader import RawDocument
from ingestion_governance.pipeline import IngestionPipeline


class _StubEmbeddingProvider:
    dimension = 1

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [[1.0] for _ in texts]


def _raw(relative_path: str, body: str, front_matter: dict | None = None) -> RawDocument:
    front_matter = front_matter or {}
    return RawDocument(
        relative_path=relative_path,
        raw_bytes=(str(front_matter) + body).encode(),
        front_matter=front_matter,
        body=body,
    )


def _build_pipeline(InMemoryDocumentRepository, InMemoryChunkRepository, InMemoryVectorStore):
    document_repo = InMemoryDocumentRepository()
    chunk_repo = InMemoryChunkRepository()
    vector_store = InMemoryVectorStore()
    pipeline = IngestionPipeline(
        document_repo=document_repo,
        chunk_repo=chunk_repo,
        vector_store=vector_store,
        embedding_provider=_StubEmbeddingProvider(),
        chunker=FixedSizeChunker(chunk_size_tokens=20, overlap_tokens=0),
        auditor=DuplicateAuditor(document_repo),
    )
    return pipeline, document_repo, chunk_repo, vector_store


async def test_superseded_document_is_tracked_but_not_indexed(
    InMemoryDocumentRepository, InMemoryChunkRepository, InMemoryVectorStore
) -> None:
    pipeline, document_repo, chunk_repo, vector_store = _build_pipeline(
        InMemoryDocumentRepository, InMemoryChunkRepository, InMemoryVectorStore
    )
    raw = _raw(
        "hr/pto_draft.md",
        "Some draft PTO content that is long enough to chunk into pieces.",
        front_matter={"status": "superseded", "superseded_by": "pto_final.md"},
    )

    outcome = await pipeline.ingest_document(raw)

    assert outcome.action == "ingest"
    assert outcome.chunk_count == 0
    document = await document_repo.get("hr--pto_draft")
    assert document is not None
    assert document.status == "superseded"
    assert document.superseded_by == "pto_final.md"
    assert await chunk_repo.list_by_doc("hr--pto_draft") == []
    assert vector_store.upserted_doc_ids == []


async def test_active_to_superseded_transition_clears_previously_indexed_chunks(
    InMemoryDocumentRepository, InMemoryChunkRepository, InMemoryVectorStore
) -> None:
    pipeline, document_repo, chunk_repo, vector_store = _build_pipeline(
        InMemoryDocumentRepository, InMemoryChunkRepository, InMemoryVectorStore
    )
    active_raw = _raw("hr/policy.md", "Active policy content long enough to produce a chunk.")
    await pipeline.ingest_document(active_raw)
    assert await chunk_repo.list_by_doc("hr--policy") != []

    superseded_raw = _raw(
        "hr/policy.md",
        "Active policy content long enough to produce a chunk, now revised.",
        front_matter={"status": "superseded", "superseded_by": "policy_v2.md"},
    )
    await pipeline.ingest_document(superseded_raw)

    assert await chunk_repo.list_by_doc("hr--policy") == []
    assert vector_store.deleted_doc_ids.count("hr--policy") >= 1


async def test_prune_deleted_removes_documents_missing_from_disk(
    InMemoryDocumentRepository, InMemoryChunkRepository, InMemoryVectorStore
) -> None:
    pipeline, document_repo, chunk_repo, vector_store = _build_pipeline(
        InMemoryDocumentRepository, InMemoryChunkRepository, InMemoryVectorStore
    )
    raw = _raw("hr/old_doc.md", "Content that used to exist on disk and got ingested once.")
    await pipeline.ingest_document(raw)
    assert await document_repo.get("hr--old_doc") is not None

    outcomes = await pipeline.prune_deleted(raw_documents=[])

    assert len(outcomes) == 1
    assert outcomes[0].doc_id == "hr--old_doc"
    assert outcomes[0].action == "prune"
    assert await document_repo.get("hr--old_doc") is None
    assert await chunk_repo.list_by_doc("hr--old_doc") == []
    assert "hr--old_doc" in vector_store.deleted_doc_ids


async def test_prune_deleted_keeps_documents_still_present_on_disk(
    InMemoryDocumentRepository, InMemoryChunkRepository, InMemoryVectorStore
) -> None:
    pipeline, document_repo, _, _ = _build_pipeline(
        InMemoryDocumentRepository, InMemoryChunkRepository, InMemoryVectorStore
    )
    raw = _raw("hr/current_doc.md", "Content that is still present on disk right now.")
    await pipeline.ingest_document(raw)

    outcomes = await pipeline.prune_deleted(raw_documents=[raw])

    assert outcomes == []
    assert await document_repo.get("hr--current_doc") is not None
