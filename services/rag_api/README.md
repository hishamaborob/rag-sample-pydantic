# services/rag_api

Built across **Stage 2** (PydanticAI orchestrator + citations), **Stage 3** (guardrails), and **Stage 4** (caching, `/metrics`, `/feedback`). FastAPI app that connects to `services/mcp_retrieval_server` and never talks to storage directly.

See [`docs/02-phase2-retrieval-mcp-generation.md`](../../docs/02-phase2-retrieval-mcp-generation.md) and [`docs/03-phase3-eval-guardrails-observability.md`](../../docs/03-phase3-eval-guardrails-observability.md) once those stages land.
