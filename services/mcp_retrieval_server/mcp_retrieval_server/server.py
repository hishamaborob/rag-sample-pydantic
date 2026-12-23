"""MCP server — wires concrete adapters, registers the three retrieval tools.

    uv run mcp-retrieval-server

Transport is stdio (the `mcp` SDK's default for `MCPServer.run()`), which is
what lets `services/rag_api`'s agent — and this stage's own integration test
— spawn this module as a subprocess and talk MCP over its stdin/stdout.
"""

from __future__ import annotations

from contracts import (
    AccessContext,
    DocumentRecord,
    EmbeddingProvider,
    RetrievalRequest,
    RetrievedChunk,
)
from mcp.server.mcpserver import MCPServer
from providers import (
    CrossEncoderReranker,
    DynamoDbDocumentRepository,
    FastEmbedEmbeddingProvider,
    FastEmbedSparseEmbeddingProvider,
    OllamaEmbeddingProvider,
    QdrantVectorStore,
    Settings,
    build_dynamo_resource,
)
from qdrant_client import AsyncQdrantClient

from .retrieval.hybrid_search import HybridSearchEngine
from .retrieval.query_rewriter import build_model, build_query_rewrite_agent
from .tools import RetrievalTools


def build_tools(settings: Settings | None = None) -> RetrievalTools:
    settings = settings or Settings()
    dynamo = build_dynamo_resource(settings)
    document_repo = DynamoDbDocumentRepository(dynamo.Table("documents"))

    embedding_provider: EmbeddingProvider
    if settings.embedding_provider == "ollama":
        embedding_provider = OllamaEmbeddingProvider(
            base_url=settings.ollama_base_url,
            model=settings.ollama_embedding_model,
        )
    else:
        embedding_provider = FastEmbedEmbeddingProvider()

    qdrant_client = AsyncQdrantClient(url=settings.qdrant_url)
    vector_store = QdrantVectorStore(
        qdrant_client,
        collection_name=settings.qdrant_collection,
        vector_size=embedding_provider.dimension,
    )
    search_engine = HybridSearchEngine(
        vector_store=vector_store,
        embedding_provider=embedding_provider,
        sparse_embedding_provider=FastEmbedSparseEmbeddingProvider(),
        reranker=CrossEncoderReranker(model_name=settings.reranker_model),
    )

    # Model routing: query decomposition is a much simpler task than answer
    # generation, so it's allowed its own (smaller/faster) model via
    # OLLAMA_REWRITE_MODEL (settings.effective_rewrite_model). Defaults to
    # OLLAMA_GENERATION_MODEL — i.e. routing is opt-in — because pointing it
    # at a *different* model only pays off if your Ollama instance has
    # enough memory to keep both models resident; otherwise every request
    # thrashes on a model swap and loses more than the smaller model saves.
    # See docs/03-phase3-eval-guardrails-observability.md for the trade-off.
    rewrite_model = build_model(
        use_mock=settings.use_mock_llm,
        base_url=settings.ollama_base_url,
        model_name=settings.effective_rewrite_model,
    )
    return RetrievalTools(
        document_repo=document_repo,
        search_engine=search_engine,
        query_rewrite_agent=build_query_rewrite_agent(rewrite_model),
    )


def build_server(tools: RetrievalTools | None = None) -> MCPServer:
    tools = tools or build_tools()
    mcp = MCPServer(name="rag-retrieval")

    @mcp.tool()
    async def search_knowledge_base(request: RetrievalRequest) -> list[RetrievedChunk]:
        """Hybrid dense+sparse search over the knowledge base, ACL-filtered to the caller's role."""
        return await tools.search_knowledge_base(request)

    @mcp.tool()
    async def get_document_metadata(doc_id: str) -> DocumentRecord | None:
        """Look up a single document's manifest entry (status, ACL roles, version)."""
        return await tools.get_document_metadata(doc_id)

    @mcp.tool()
    async def list_accessible_collections(access: AccessContext) -> list[str]:
        """List the top-level document folders visible to this caller's role."""
        return await tools.list_accessible_collections(access)

    return mcp


def main() -> None:
    build_server().run()


if __name__ == "__main__":
    main()
