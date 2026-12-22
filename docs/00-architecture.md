# 00 — Architecture

## 1. Why this project exists

Most RAG tutorials show a vector store and an LLM call and stop there. That's not what makes RAG hard in production. The hard parts are: who is allowed to see which chunk, whether the index is stale, whether retrieval actually found the right passage, whether the model is answering from the passage or hallucinating around it, and whether the whole round trip is fast enough to be usable. This project is organized so each of those concerns gets its own stage, its own doc, and its own swappable interface — so you can learn each one in isolation instead of as one tangled script.

## 2. System overview

```mermaid
flowchart LR
    subgraph Client
        WEB[apps/web<br/>React + TS]
    end

    subgraph Orchestration
        API[services/rag_api<br/>FastAPI + PydanticAI agent]
    end

    subgraph ToolBoundary["Tool boundary (MCP)"]
        MCP[services/mcp_retrieval_server]
    end

    subgraph Storage
        DDB[(DynamoDB Local<br/>manifests, ACL, chunks, feedback)]
        QD[(Qdrant<br/>dense + sparse vectors, ACL payload filter)]
    end

    subgraph Ingestion
        ING[services/ingestion_governance]
    end

    subgraph Models
        OLL[Ollama<br/>qwen3 generation / embeddinggemma]
        CE[local cross-encoder<br/>reranker]
    end

    subgraph Eval
        EV[services/eval_runner]
    end

    subgraph Observability
        LF[Langfuse]
        PR[Prometheus]
        GF[Grafana]
    end

    WEB -->|query + role| API
    API -->|MCP tool calls| MCP
    MCP --> QD
    MCP --> DDB
    MCP --> CE
    API --> OLL
    MCP --> OLL
    ING --> DDB
    ING --> QD
    ING --> OLL
    API -->|traces/scores| LF
    API -->|/metrics| PR
    PR --> GF
    EV --> MCP
    EV --> LF
    API -->|answer + citations| WEB
    WEB -->|feedback| API
    API -->|/feedback| DDB
```

Everything that crosses a box boundary in this diagram crosses it as a `packages/contracts` Pydantic model, not a raw dict — that's the whole point of having the contracts package exist before any service does.

## 3. Query-time data flow

```mermaid
sequenceDiagram
    participant U as User (apps/web)
    participant A as rag_api (PydanticAI agent)
    participant M as mcp_retrieval_server
    participant Q as Qdrant
    participant D as DynamoDB
    participant L as Ollama (LLM)

    U->>A: query + role (AccessContext)
    A->>A: input guardrails
    A->>L: query rewrite / decomposition
    A->>M: search_knowledge_base(RetrievalRequest)
    M->>Q: hybrid dense+sparse search, ACL payload filter applied pre-retrieval
    Q-->>M: candidate chunks + scores
    M->>M: cross-encoder rerank
    M-->>A: RetrievedChunk[]
    A->>L: generate(context, question) -> RAGAnswer
    A->>A: output guardrails
    A->>D: (async) trace/latency metadata
    A-->>U: RAGAnswer (answer + citations + latency_ms)
    U->>A: POST /feedback (Yes/No)
    A->>D: FeedbackEvent
```

The ACL filter is applied **inside** the Qdrant search call (a payload filter on `acl_roles`), not as a post-hoc check on returned results. This is "pre-retrieval ACL filtering" — it means a `finance`-only chunk is mathematically excluded from the HNSW search for an `engineering` user, not just hidden from the response. That distinction matters: post-filtering can starve `top_k` (you ask for 8, get 3 back because 5 were filtered out) and it leaks the chunk's existence through timing/ranking side channels. Pre-filtering avoids both.

## 4. Ingestion-time data flow

```mermaid
sequenceDiagram
    participant F as data/sample_docs/**
    participant I as ingestion_governance
    participant D as DynamoDB
    participant Q as Qdrant
    participant E as Ollama (embeddings)

    F->>I: load raw files + front-matter
    I->>I: content hash, compare against DocumentRecord.content_hash in D
    alt unchanged
        I->>I: skip (no-op)
    else new or changed
        I->>I: audit (duplicate / superseded detection)
        I->>I: chunk (fixed | structure_aware | sentence_window)
        I->>E: embed(chunk texts)
        I->>D: put DocumentRecord + ChunkRecord[]
        I->>Q: upsert vectors + ACL payload
    end
```

This hash-diff is what makes re-ingestion incremental (Stage 3): re-running the pipeline over an unchanged file is a cheap no-op, and a changed file only re-embeds and re-upserts itself, not the whole corpus.

## 5. Shared contracts (`packages/contracts`)

This is the only package every service is allowed to depend on directly. It has two halves:

**Data models** (`contracts/models.py`) — `AccessContext`, `DocumentRecord`, `ChunkRecord`, `RetrievalRequest`, `RetrievedChunk`, `Citation`, `RAGAnswer`, `EvalCase`, `FeedbackEvent`. These are the nouns that cross service boundaries.

**Protocol interfaces** — the verbs, each with a real adapter and (where relevant) a deterministic fake:

| Protocol | File | Real adapter (later stage) | Test/offline adapter |
|---|---|---|---|
| `LLMProvider` | `providers.py` | Ollama (`qwen3:*`) | Deterministic mock |
| `EmbeddingProvider` | `providers.py` | Ollama (`embeddinggemma`) | `fastembed` / `sentence-transformers` |
| `Reranker` | `providers.py` | local cross-encoder | same (already local) |
| `Chunker` | `chunkers.py` | fixed / structure-aware / sentence-window | same (pure functions) |
| `DocumentRepository`, `ChunkRepository`, `FeedbackRepository` | `storage.py` | DynamoDB (boto3) | in-memory fake |
| `VectorStore` | `storage.py` | Qdrant | in-memory fake |

Every one of these is a `typing.Protocol` marked `@runtime_checkable`. Services take the Protocol type in their constructors/dependency injection — never a concrete class — so swapping Ollama for another provider, or Qdrant for another vector store, is a one-file change at the edge, not a refactor.

## 6. Service responsibilities

| Service | Responsibility | Depends on |
|---|---|---|
| `services/ingestion_governance` | Load, dedupe, ACL-tag, chunk, embed, write to storage | `contracts`, Ollama (embeddings) |
| `services/mcp_retrieval_server` | Hybrid search + ACL filtering + rerank + query rewrite, exposed as MCP tools | `contracts`, Qdrant, DynamoDB, Ollama |
| `services/rag_api` | Orchestrates the agent, guardrails, caching, tracing, `/feedback`, `/metrics` | `contracts`, `mcp_retrieval_server` (as an MCP client), Ollama |
| `services/eval_runner` | Golden-set scoring (Recall@K, MRR, RAG Triad) against the live stack | `contracts`, `mcp_retrieval_server`, Langfuse |
| `apps/web` | Role-aware query UI, citation/latency inspector, feedback buttons | `rag_api` HTTP API |

`rag_api` never imports `boto3` or `qdrant-client`. It only ever talks to `mcp_retrieval_server` over MCP. That's the "Tool Boundary" in the diagram — it exists so the agent's reasoning loop can't accidentally become coupled to storage internals.

## 7. Local infrastructure topology

`infra/docker-compose.yml` brings up ten services on a shared `rag-net` bridge network:

| Service | Port(s) | Purpose |
|---|---|---|
| `dynamodb-local` | 8000 | Manifests, chunk metadata, ACL rules, feedback events |
| `qdrant` | 6333 (REST + `/dashboard`), 6334 (gRPC) | HNSW vector index, hybrid search, ACL payload filter |
| `prometheus` | 9090 | Scrapes `rag_api` `/metrics` (target goes live in Stage 4) |
| `grafana` | 3001 → container 3000 | Pre-provisioned Prometheus datasource + placeholder dashboard (built out in Stage 4) |
| `langfuse-web` | 3000 | Self-hosted Langfuse UI + public API (`docs/03-...md` §6) |
| `langfuse-worker` | — (internal) | Background ingestion: writes traces/scores into ClickHouse |
| `langfuse-postgres` | — (internal) | Langfuse's own app data (org/project/user/API-key records) |
| `langfuse-clickhouse` | — (internal) | Langfuse's trace/score analytics store — what `eval_runner` ultimately writes into |
| `langfuse-redis` | — (internal) | Langfuse's ingestion queue/cache |
| `langfuse-minio` | 9002 (S3 API), 9003 (console) | S3-compatible blob storage for Langfuse's event/media uploads |

Ollama is **not** containerized — it runs on the host at `http://localhost:11434` and is reached directly by host-run Python processes during development. Langfuse's five supporting services (`infra/langfuse.env`) are intentionally not real secrets — see that file's header for why checking generated-but-fixed credentials into git is fine here, the same reasoning as DynamoDB Local's `"local"/"local"` credentials in `.env.example`. `LANGFUSE_INIT_*` auto-provisions one org/project/user/API-key pair on first boot, so `docker compose up` gives you a working, logged-in-capable Langfuse with no manual sign-up step — those same keys are already wired into `.env.example`.

`infra/Makefile` wraps the common commands (`make up`, `make down`, `make logs`, `make bootstrap-dynamodb`, `make reset`).

## 8. Environment configuration

See `.env.example` for the full list. The categories: Ollama endpoint/models (+ `USE_MOCK_LLM` for offline runs), the reranker model name, DynamoDB Local connection, Qdrant connection, Langfuse keys, and `rag_api` host/port/log level. Nothing in `.env.example` is a real secret for local dev — DynamoDB Local and Qdrant are unauthenticated on localhost.

## 9. Stage roadmap recap

| Stage | Delivers |
|---|---|
| 0 (this stage) | Repo scaffold, contracts, infra topology, sample dataset, architecture doc |
| 1 | `services/ingestion_governance` — auditor, ACL tagger, 3 chunkers, ingestion CLI |
| 2 | `services/mcp_retrieval_server` + `services/rag_api` wiring — hybrid search, query rewrite, rerank, citations |
| 3 | `services/eval_runner`, incremental re-indexing, input/output guardrails |
| 4 | Latency caching, Prometheus/Grafana, `/feedback` |
| 5 | `apps/web`, e2e smoke tests, refresher cheatsheet |

One stage per turn; each stage ends with a verification checklist and stops for confirmation before the next begins — see `CLAUDE.md`.

## 10. Key design decisions

- **Protocols over inheritance.** `typing.Protocol` gives structural typing — a mock LLM provider doesn't need to subclass anything, it just needs the right method signature. This keeps test doubles trivial to write.
- **MCP as the only path to storage from the agent.** This mirrors how you'd want a real agent deployed: the LLM's tool-calling surface is a small, auditable set of retrieval tools, not "does whatever `boto3` lets it do."
- **Pre-retrieval ACL filtering, not post-filtering.** Covered in §3 — it's both a correctness and a security property, not just a performance optimization.
- **Dual observability stacks on purpose.** Langfuse answers "was this specific answer good, and what did it cost in tokens/time through the LLM calls" (trace-level, qualitative). Prometheus/Grafana answers "is the system healthy right now across all traffic" (aggregate, operational). They're complementary, not redundant — Stage 3 wires the former, Stage 4 the latter.
- **Offline-first testing.** Every Protocol has a deterministic, non-network adapter. The core test suite must pass with no Ollama daemon and no Docker services running — Docker/Ollama are for integration tests and the live demo, never a hard dependency of `pytest` on its own.
