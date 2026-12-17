# 02 — Phase 2: Retrieval, MCP & Generation

Stage 2 builds `services/mcp_retrieval_server/` (hybrid dense+sparse search, query decomposition, reranking, exposed as three MCP tools) and `services/rag_api/` (a PydanticAI orchestrator agent that calls those tools over a real MCP connection and returns a structured, cited answer). This doc covers the concepts: hybrid search and RRF fusion, the MCP tool boundary, PydanticAI agents with `TestModel`, and three real design decisions this stage forced — including a bug a test actually caught.

## 1. Why hybrid dense+sparse search

Dense embeddings are good at *meaning* — "how do I fix a connectivity problem" finds a VPN troubleshooting doc even without the word "VPN." They're bad at *exact tokens* — a policy code like `POL-FIN-409` or an error code like `ERR-VPN-712` isn't really "meaningful" in embedding space; it's a near-arbitrary string, and a dense model has no particular reason to put it close to a question that quotes it. BM25-style sparse retrieval is the opposite: it's exact-term matching with TF/IDF weighting, so `ERR-VPN-712` in the query matches `ERR-VPN-712` in a chunk almost by construction, regardless of surrounding wording.

This is exactly why the sample dataset (`data/sample_docs/`) pairs conceptual policy text with literal codes — to make this trade-off observable, not theoretical.

### How it's implemented

Each chunk gets **two** vectors in Qdrant, stored as named vectors on one point (`packages/providers/providers/storage/qdrant_store.py`):

- `"dense"` — from an `EmbeddingProvider` (offline `fastembed`/`BAAI/bge-small-en-v1.5`, 384-dim, or Ollama `embeddinggemma`).
- `"sparse"` — from a `SparseEmbeddingProvider` (`fastembed`'s `Qdrant/bm25`). BM25 is asymmetric: `embed_documents()` computes term-frequency weights at index time, `embed_query()` computes 0/1 term-presence weights at query time — that's why `SparseEmbeddingProvider` has two methods, not one.

`VectorStore.search()` runs both branches as Qdrant `Prefetch` queries (each over-fetching `top_k × 4` candidates) and fuses them with **Reciprocal Rank Fusion** (`FusionQuery(fusion=Fusion.RRF)`) — RRF combines two *rankings*, not two raw scores, which sidesteps the usual "dense and sparse scores aren't on the same scale" problem entirely. Passing `sparse_vector=None` falls back to a plain dense-only `query_points` call — that's what keeps Stage 1's original dense-only behavior working unchanged.

### The schema migration this forced

Stage 1's `chunks` collection was created with a single anonymous vector (`vectors_config=VectorParams(...)`). Named vectors are a different, incompatible collection schema — Qdrant can't add a named vector to an existing anonymous-vector collection. So this stage:

1. Extended `QdrantVectorStore` to create collections with `vectors_config={"dense": ...}` + `sparse_vectors_config={"sparse": ...}`.
2. Extended `services/ingestion_governance`'s `IngestionPipeline` with an optional `sparse_embedding_provider` field, and the CLI now always wires one in (`FastEmbedSparseEmbeddingProvider`).
3. Required deleting and re-ingesting the real `chunks` collection (local dev data — no migration script, just `curl -X DELETE .../collections/chunks` + `uv run ingest`).

This also surfaced a real gap worth naming: the ingestion **auditor only checks DynamoDB** for "already ingested." Wiping Qdrant alone (without also clearing DynamoDB) leaves the auditor confidently reporting `[skip] ... unchanged` for documents that now have zero vectors — the two stores drifted out of sync. The fix at the time was operational (reset both together); a more complete auditor would cross-check `VectorStore` state too, which is a natural Stage 3 hardening item, not solved here.

## 2. PydanticAI query decomposition — and its most important caveat

`mcp_retrieval_server/retrieval/query_rewriter.py` is a small `pydantic_ai.Agent[AccessContext, QueryPlan]` that turns one query into up to 3 focused sub-queries (`output_type=QueryPlan`, `deps_type=AccessContext` — the project's required "typed `output_type`, `RunContext` dependency injection" pattern). Its `model` is swappable: `TestModel()` for deterministic tests, or an Ollama-backed `OpenAIChatModel` for real — Ollama's OpenAI-compatible `/v1` endpoint is PydanticAI's documented way to point at it.

**The caveat, found the hard way:** `TestModel` doesn't read the prompt. It returns schema-valid, semantically empty output (`sub_queries=['a']`, always) — useful for testing that a `QueryPlan` comes back shaped correctly, useless as an actual decomposition. If `RetrievalTools.search_knowledge_base` trusted the plan alone, every query in a no-daemon/demo run would search for `'a'`. The fix: the original query always leads the sub-query list, deduped (`list(dict.fromkeys([request.query, *plan.sub_queries]))` in `tools.py`) — the plan is strictly *additive recall*, never a replacement. This is also just good practice independent of `TestModel`: never fully trust a rewrite to preserve intent.

The same caveat shows up again in `services/rag_api`'s orchestrator agent, in a form with no equivalent fallback: `TestModel` also invents dummy *arguments* for tool calls it decides to make, so when the orchestrator's `search_knowledge_base` tool is invoked by a `TestModel`-backed agent, the query argument it receives is a placeholder, not the user's real question. There's no "always include the original" fix available there, because by the time the tool fires, the only place the real question exists is the agent's own prompt. `tests/test_cross_process_integration.py` documents this explicitly rather than asserting semantic correctness it can't deliver with `TestModel` — it proves the two-process wiring works, and leaves retrieval-quality claims to `mcp_retrieval_server`'s own integration tests (which use real offline embeddings end to end, no `TestModel` involved).

## 3. Cross-encoder reranking

`packages/providers/providers/rerankers/cross_encoder.py`'s `CrossEncoderReranker` wraps `sentence-transformers`' `cross-encoder/ms-marco-MiniLM-L-6-v2` — independently swappable, no Ollama involvement, per the tech stack's explicit requirement. A cross-encoder scores `(query, chunk)` pairs *jointly* through one forward pass, which is strictly more accurate than dense/sparse scores computed independently per vector, but far too slow to run over an entire corpus — hence it only reranks the already-narrowed hybrid-search candidate set, applied once per request in `HybridSearchEngine.search()` against the *primary* query (sub-queries exist to widen recall; only one of them gets to drive final ranking).

The live smoke test in this stage's verification checklist shows this clearly: asking `engineering` "What error code appears for a VPN handshake failure?" ranks the chunk containing the actual error-code table at **5.50**, while the next-most-similar VPN chunk scores **0.62** — a gap dense/sparse retrieval alone wouldn't produce as cleanly, because the reranker is scoring relevance to the *whole question*, not just token/embedding overlap.

## 4. The MCP tool boundary, concretely

`services/mcp_retrieval_server` exposes exactly three tools via the official `mcp` SDK (`mcp.server.mcpserver.MCPServer` — the SDK renamed `FastMCP` to `MCPServer` in `mcp` 2.x; same thing, new name):

| Tool | Backed by |
|---|---|
| `search_knowledge_base(request: RetrievalRequest)` | query decomposition → `HybridSearchEngine` → cross-encoder rerank |
| `get_document_metadata(doc_id: str)` | `DocumentRepository.get()` |
| `list_accessible_collections(access: AccessContext)` | folder names from `active` documents whose `acl_roles` the caller's role can see |

`RetrievalTools` (`tools.py`) holds the actual logic and is tested directly with fakes — `server.py` only wires concrete adapters and registers thin `@mcp.tool()` wrappers around it. One test (`test_server_transport.py`) runs the *real* `MCPServer` against in-memory MCP streams (`mcp.shared.memory.create_client_server_memory_streams`) to prove tool registration, JSON-schema generation from the `contracts` Pydantic models, and structured-content round-tripping all actually work — not just that `RetrievalTools`' Python methods do.

`services/rag_api`'s orchestrator agent never imports Qdrant, DynamoDB, or any `packages/providers` adapter. Its only dependency is `RetrievalClient` (`rag_api/mcp_client.py`), a small Protocol satisfied by `McpRetrievalClient`, which wraps a real `mcp.ClientSession` talking to `mcp_retrieval_server` over stdio — spawned as `uv run mcp-retrieval-server`, a genuinely separate OS process. That's the Tool Boundary from `docs/00-architecture.md` §6 made literal: the agent's reasoning loop can only reach storage through an auditable MCP tool call, never through a Python import.

## 5. Structured citations, built programmatically

`RAGAnswer.citations` is never parsed out of the model's free-text answer. `agent.py`'s `search_knowledge_base` tool appends every chunk it retrieves to `AgentDeps.retrieved_chunks`; after the agent run finishes, `_build_citations()` dedupes those chunks by `chunk_id`, caps at 5, and resolves each one's real `source_path` via a second real tool call (`get_document_metadata`) rather than reusing `doc_id` as a stand-in. This is deliberate: an LLM's wording can drift or omit a source even when it used it, and parsing citations out of generated text is exactly the kind of fragile-NLP approach this project avoids elsewhere (see the auditor's hash-based, not similarity-based, duplicate detection in `docs/01`). Whatever the model says, the citation list reflects what retrieval actually returned.

## 6. Design decisions worth calling out

- **`packages/providers` keeps growing, not `services/*`.** This stage added `FastEmbedSparseEmbeddingProvider` and `CrossEncoderReranker` there, continuing the Stage 1 pattern: any adapter satisfying a `contracts` Protocol belongs in the shared package, so later stages (`eval_runner` in Stage 3, for instance) reuse it instead of re-wiring their own copy.
- **No separate `OllamaLLMProvider`/`MockLLMProvider` were built this stage**, even though `contracts.LLMProvider` has existed, unused, since Stage 0. PydanticAI's own `Model` abstraction (`TestModel` vs. an Ollama-backed `OpenAIChatModel`) already provides the same swappability property for both agentic flows in this stage (query rewriting, final generation) — building a second, redundant "LLMProvider-backed PydanticAI Model" wrapper purely to exercise the pre-existing Protocol would have been complexity with no behavior it doesn't already have. `LLMProvider` stays defined in `contracts` for any future non-agentic direct-generate call site; nothing in Stage 2 needs it.
- **`rag_api`'s MCP client is hand-wired against the official `mcp` SDK, not `pydantic_ai`'s native MCP toolset.** PydanticAI's built-in MCP integration requires the third-party `fastmcp` client package as a separate dependency; this project's MCP server is already built on the official `mcp` SDK (per the tech stack's explicit "official mcp / FastMCP Python SDK" requirement). Rather than depend on two different MCP client implementations, `rag_api`'s orchestrator exposes `search_knowledge_base` as an ordinary `@agent.tool`-decorated function whose body calls a real `mcp.ClientSession` — the agent still decides when and how often to call it, same tool-calling loop either way, just without the extra dependency.

## 7. Running it yourself

```bash
# Offline/no-daemon (what every automated test in this stage uses):
USE_MOCK_LLM=true EMBEDDING_PROVIDER=offline uv run python -c "
import asyncio
from contracts import AccessContext, RetrievalRequest
from mcp_retrieval_server.server import build_tools

async def main():
    tools = build_tools()
    request = RetrievalRequest(
        query='What error code appears for a VPN handshake failure?',
        access=AccessContext(user_id='u1', role='engineering'),
    )
    for r in await tools.search_knowledge_base(request):
        print(r.rerank_score, r.chunk.doc_id, r.chunk.text[:60])

asyncio.run(main())
"

# Real end-to-end (requires a running Ollama daemon with qwen3:8b + embeddinggemma pulled):
# Just this one command — rag-api spawns its own mcp-retrieval-server subprocess
# internally via connect_stdio(); do NOT also start mcp-retrieval-server separately,
# it won't be the instance rag-api talks to.
uv run rag-api

# In another terminal — qwen3:8b is a "thinking" model and this involves two LLM
# calls (decide to search, then generate the final answer) plus embedding/rerank,
# so a real response commonly takes 30-90s. Use a generous --max-time, not curl's
# default-less "hang forever and assume it's broken":
curl -s --max-time 180 localhost:8001/query -X POST -H 'content-type: application/json' \
  -d '{"query": "What error code appears for a VPN handshake failure?", "user_id": "u1", "role": "engineering"}'
```

### If you get a 500 instead of an answer

The most likely cause is an **embedding dimension mismatch**: the `chunks` Qdrant collection is built with whichever `EmbeddingProvider`'s dimension was active the *last* time `uv run ingest` populated it (384-dim for `--embedding-provider offline`'s `fastembed`, 768-dim for `--embedding-provider ollama`'s `embeddinggemma`). If the running services default to one provider but the collection was last ingested with the other, Qdrant rejects the query outright. `QdrantVectorStore` now raises a clear `ValueError` naming the mismatch and the fix (`infra/docker-compose.yml`'s `chunks` collection is local dev data — delete it and re-ingest with the provider you intend to actually run with) instead of surfacing a cryptic error. `rag_api`'s MCP client was also hardened (`McpToolError`) to surface the server's real error text instead of crashing with an opaque `TypeError` when a tool call fails.
