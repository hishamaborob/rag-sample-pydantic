from datetime import UTC, datetime

from contracts import AccessContext, DocumentRecord, RetrievalRequest, RetrievedChunk
from mcp_retrieval_server.retrieval.query_rewriter import build_model, build_query_rewrite_agent
from mcp_retrieval_server.tools import RetrievalTools
from providers import StaticPromptProvider

ACCESS = AccessContext(user_id="u1", role="finance")


class RecordingSearchEngine:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def search(
        self, sub_queries: list[str], access: AccessContext, top_k: int, use_hybrid: bool
    ) -> list[RetrievedChunk]:
        self.calls.append(sub_queries)
        return []


def _build_tools(
    FakeDocumentRepository,
    search_engine: RecordingSearchEngine,
    documents: list[DocumentRecord],
) -> RetrievalTools:
    document_repo = FakeDocumentRepository(documents)
    agent = build_query_rewrite_agent(build_model(use_mock=True), StaticPromptProvider())
    return RetrievalTools(
        document_repo=document_repo, search_engine=search_engine, query_rewrite_agent=agent
    )


async def test_search_knowledge_base_always_includes_original_query_first(
    FakeDocumentRepository,
) -> None:
    search_engine = RecordingSearchEngine()
    tools = _build_tools(FakeDocumentRepository, search_engine, documents=[])

    request = RetrievalRequest(query="original question", access=ACCESS)
    await tools.search_knowledge_base(request)

    assert search_engine.calls[0][0] == "original question"


async def test_search_knowledge_base_dedupes_sub_queries(FakeDocumentRepository) -> None:
    search_engine = RecordingSearchEngine()
    tools = _build_tools(FakeDocumentRepository, search_engine, documents=[])

    # TestModel always returns the same dummy plan regardless of input, so the
    # original query and the plan's sub-query will collide — dedup must hold.
    request = RetrievalRequest(query="original question", access=ACCESS)
    await tools.search_knowledge_base(request)

    assert len(search_engine.calls[0]) == len(set(search_engine.calls[0]))


async def test_get_document_metadata_returns_none_for_unknown_doc(FakeDocumentRepository) -> None:
    tools = _build_tools(FakeDocumentRepository, RecordingSearchEngine(), documents=[])
    assert await tools.get_document_metadata("missing-doc") is None


async def test_list_accessible_collections_filters_by_role(FakeDocumentRepository) -> None:
    documents = [
        DocumentRecord(
            doc_id="pub-doc",
            source_path="public/overview.md",
            content_hash="h1",
            acl_roles=["public"],
            status="active",
            updated_at=datetime(2026, 1, 1, tzinfo=UTC),
        ),
        DocumentRecord(
            doc_id="fin-doc",
            source_path="finance/expense_policy.md",
            content_hash="h2",
            acl_roles=["employee", "finance"],
            status="active",
            updated_at=datetime(2026, 1, 1, tzinfo=UTC),
        ),
        DocumentRecord(
            doc_id="eng-doc",
            source_path="engineering/deployment_policy.md",
            content_hash="h3",
            acl_roles=["engineering"],
            status="active",
            updated_at=datetime(2026, 1, 1, tzinfo=UTC),
        ),
    ]
    tools = _build_tools(FakeDocumentRepository, RecordingSearchEngine(), documents)

    assert await tools.list_accessible_collections(ACCESS) == ["finance", "public"]
