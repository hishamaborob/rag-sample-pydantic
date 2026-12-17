You are helping me build a hands-on, learning-focused production-grade RAG sample project organized around 13 core engineering pillars across data governance, retrieval precision, agent orchestration, evaluation, and observability.

### Target Tech Stack
- **Backend & Agents:** Python 3.12+, `uv` (or `pip`), **FastAPI**, **Pydantic v2**, and **PydanticAI** (using current V2 patterns: typed `output_type`, dependency injection via `RunContext`, and MCP integration).
- **Local LLM Runtime (default):** **Ollama** at `http://localhost:11434`, accessed only through a swappable `LLMProvider` adapter. Default generation model: `qwen3:8b`; use `qwen3:4b` on resource-constrained machines or `qwen3:14b` when sufficient memory is available. Default embedding model: `embeddinggemma` (300M). Use a local `sentence-transformers` cross-encoder (default `cross-encoder/ms-marco-MiniLM-L-6-v2`) for reranking; it remains independently swappable and is not coupled to Ollama.
- **Tool Boundary:** **MCP Server** (using official `mcp` / FastMCP Python SDK over stdio/streamable-HTTP) exposing retrieval, document inspection, and index-status tools so the PydanticAI agent never couples directly to storage internals.
- **Storage & Search:**
  - **AWS DynamoDB** (using **DynamoDB Local** in `docker-compose.yml` + `boto3` behind a repository interface) for document manifests, content hashes (change detection), ACL rules, chunk metadata, and user feedback events.
  - **Qdrant** (local Docker container) for HNSW vector indexing, pre-retrieval ACL payload filtering, and dense + sparse/BM25 hybrid search.
- **Observability & Metrics:**
  - **Langfuse** (OpenTelemetry instrumentation via Langfuse Python SDK / OTel exporter) for trace spans (query rewrite, retrieval, rerank, generation, guardrails), prompt/model cost tracking, and golden-set evaluation scores.
  - **Prometheus + Grafana** (pre-provisioned dashboard + datasource in `infra/`) for system metrics: end-to-end latency histograms (tracking a <3s target), per-stage latency, cache hit/miss ratios, guardrail block counts, and feedback acceptance rate.
- **Frontend:** **React + TypeScript + Vite** thin client with role selector (e.g., `employee`, `hr`, `finance`, `engineering`), answer + inline citations view, retrieved-chunk & latency waterfall inspector, and "Was this helpful? Yes/No" feedback buttons.
- **Local / Offline Fallback Mode:** Ollama is the normal local-development provider. Support core tests and demos without a running Ollama daemon through local embeddings/reranking (e.g., `fastembed` / `sentence-transformers`) and a deterministic mock LLM provider. External providers are optional adapters, never required for tests.

### Core Goals
1. **Strict Stage-by-Stage Execution (ONE STAGE PER TURN):** Never implement multiple stages in one turn. Complete the current stage, run/provide verification commands, write its phase doc, and **STOP and wait for my explicit confirmation** before starting the next stage.
2. **Decoupled Architecture:** Keep boundaries strict via interfaces/protocols, Pydantic contracts, and MCP tools so chunkers, embedding models, vector stores, rerankers, LLMs, and guardrails can be swapped independently.
3. **Documentation Per Phase:** Maintain clear, thorough Markdown docs per phase so I can learn each concept and refresh my memory quickly later.

### Repository Layout
- `packages/contracts/`: Shared Pydantic v2 models (`DocumentRecord`, `ChunkRecord`, `AccessContext`, `RetrievalRequest`, `RetrievedChunk`, `Citation`, `RAGAnswer`, `EvalCase`, `FeedbackEvent`) + storage/provider `Protocol` interfaces.
- `services/ingestion_governance/`: Document loader, deduplication & stale-version auditor, ACL rule mapper, incremental hash-diff updater, and pluggable chunkers (`fixed`, `structure_aware`, `sentence_window`) writing manifests to DynamoDB and vectors to Qdrant.
- `services/mcp_retrieval_server/`: Standalone MCP server exposing `search_knowledge_base`, `get_document_metadata`, and `list_accessible_collections`—enforcing **pre-retrieval ACL filtering** in Qdrant, hybrid dense+sparse retrieval + PydanticAI query decomposition, and pluggable cross-encoder/score reranking.
- `services/rag_api/`: FastAPI + PydanticAI orchestrator connecting to the MCP retrieval server, applying input/output guardrails, semantic/query caching + HNSW tuning for <3s latency, OpenTelemetry/Langfuse tracing, `/metrics` for Prometheus, and `/feedback` endpoint persisting to DynamoDB.
- `services/eval_runner/`: CLI/module running a 50+ case Golden Set (`data/golden_set.jsonl`) measuring retrieval Recall@K / MRR and the **RAG Triad** (Faithfulness, Answer Relevance, Context Relevance) and logging scores to Langfuse.
- `apps/web/`: React + TypeScript UI for querying by user role, inspecting retrieved chunks, timings, and citations, and submitting Yes/No feedback.
- `infra/`: `docker-compose.yml` (DynamoDB Local, Qdrant, Prometheus, Grafana with provisioned dashboard, and optional self-hosted Langfuse or OTel collector) + `Makefile`.
- `docs/`:
  - `docs/00-architecture.md`
  - `docs/01-phase1-data-governance.md` (Use-case scoping, data auditing/cleaning, pre-retrieval ACL enforcement, and chunking strategies)
  - `docs/02-phase2-retrieval-mcp-generation.md` (Embedding selection, hybrid dense+sparse search + query rewriting, cross-encoder reranking, and LLM context/cost trade-offs)
  - `docs/03-phase3-eval-guardrails-observability.md` (Golden set & RAG Triad evaluation, continuous incremental re-indexing, input/output guardrails, <3s latency optimization, and user feedback loops)
  - `docs/04-refresher-cheatsheet.md`

### Sample Dataset (`data/sample_docs/`)
Design a realistic internal enterprise knowledge base ("AcmeCorp Policies & Runbooks") containing:
- Duplicate and superseded policy drafts (e.g., `pto_policy_2024_draft.md` vs `pto_policy_2026_final.md`) to test data auditing and incremental updates.
- Role-restricted files (`public`, `hr`, `finance`, `engineering`) to test pre-retrieval ACL filtering.
- Exact policy codes, SKUs, and error codes (e.g., `POL-FIN-409`, `ERR-VPN-712`) alongside conceptual policies to test hybrid search vs. vector-only retrieval.
- Multi-section Markdown tables and nested headings to test structure-aware and sentence-window chunking.

### Mandatory Execution Protocol (Enforce Strictly)
We will execute in **6 sequential turns (Stage 0 through Stage 5)**. You must complete **ONLY ONE STAGE PER TURN** and stop at the stage gate:
- **Turn 1 (Now — Planning Only):** Present the concrete repository structure, interface contracts, `docker-compose` topology, and confirm the 6-stage plan below. Write NO application code yet. Stop and ask: *"Ready for Stage 0?"*
- **Stage 0:** Scaffold repo, `pyproject.toml`, `infra/docker-compose.yml` (DynamoDB Local, Qdrant, Prometheus, Grafana), `packages/contracts/`, DynamoDB table bootstrap script, sample dataset (`data/sample_docs/`), an `.env.example` documenting the Ollama endpoint/model settings, and `docs/00-architecture.md`. Stop and provide a verification checklist.
- **Stage 1 (Phase 1 — Data & Governance):** Build `services/ingestion_governance/` (auditor/deduplicator, ACL tagger, fixed vs. structure-aware vs. sentence-window chunkers, DynamoDB + Qdrant ingestion CLI), unit/integration tests proving ACL isolation and chunking differences, and `docs/01-phase1-data-governance.md`. Stop and provide a verification checklist.
- **Stage 2 (Phase 2 — Retrieval, MCP & Generation):** Build `services/mcp_retrieval_server/` (Ollama embedding-provider adapter, Qdrant hybrid dense+sparse search with pre-retrieval ACL filters, PydanticAI query rewriting/decomposition, and pluggable local cross-encoder reranker) and connect a PydanticAI agent in `services/rag_api/` through the Ollama `LLMProvider` adapter, with structured citations, deterministic no-daemon tests, and `docs/02-phase2-retrieval-mcp-generation.md`. Stop and provide a verification checklist.
- **Stage 3 (Phase 3A — Evaluation, Incremental Updates & Guardrails):** Build `services/eval_runner/` (50+ golden Q&A pairs + RAG Triad scoring + Langfuse trace/score logging), incremental re-indexing pipeline (hash-diff updates/deletes in DynamoDB + Qdrant), and input/output guardrails (prompt injection + sensitive policy checks), plus tests and the first half of `docs/03-phase3-eval-guardrails-observability.md`. Stop and provide a verification checklist.
- **Stage 4 (Phase 3B — Latency, Monitoring & Feedback):** Add latency optimizations (query/embedding caching, stage-level timing instrumentation, model routing for rewrite vs. generation), Prometheus `/metrics` + Grafana JSON dashboard, `/feedback` endpoint in DynamoDB, and complete `docs/03-phase3-eval-guardrails-observability.md`. Stop and provide a verification checklist.
- **Stage 5 (Frontend & Refresher):** Build `apps/web/` (React + TypeScript role-aware RAG console + chunk/latency inspector + feedback UI), end-to-end smoke tests, and `docs/04-refresher-cheatsheet.md`. Stop with a final walkthrough.

Begin with **Turn 1 (Planning Only)** now, and wait for my confirmation before creating files.
