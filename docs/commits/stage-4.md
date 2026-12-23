# Commit message — Stage 4

```
feat: query caching, latency instrumentation, model routing, metrics, feedback

Stage 4 (Phase 3B - Latency, Monitoring & Feedback) of the RAG sample
project.

- Add contracts.RetrievalCache (Protocol) and providers.InMemoryTTLCache
  (bounded OrderedDict, LRU eviction + monotonic-clock TTL) as the one
  backing implementation
- Add rag_api.caching.CachingRetrievalClient: wraps any RetrievalClient,
  caching full search_knowledge_base results keyed by role+top_k+
  use_hybrid+normalized_query - role is part of the key so a cache hit is
  always ACL-safe by construction, never shared across roles. Lives in
  rag_api rather than mcp_retrieval_server so hit/miss metrics land in the
  one process that exposes /metrics
- Instrument per-stage latency in rag_api/agent.py: AgentDeps now
  accumulates retrieval_ms_total across every search_knowledge_base tool
  call inside one agent.run(), letting answer_question report
  input_guardrail_ms/retrieval_ms/generation_ms/agent_run_ms/
  output_guardrail_ms/citation_build_ms/total_ms on every RAGAnswer
  (generation_ms is agent_run_ms minus retrieval_ms_total - an
  approximation, since PydanticAI's tool-calling loop has no built-in seam
  between model-thinking and tool-waiting time)
- Add model routing: mcp_retrieval_server's query-rewrite agent can use a
  separate OLLAMA_REWRITE_MODEL instead of always sharing
  OLLAMA_GENERATION_MODEL, defaulting to the generation model (opt-in) to
  avoid Ollama thrashing on a model swap every request when memory cannot
  hold both resident. Verified live both the memory-residency trade-off
  and a real failure mode: routing to llama3.2 (a smaller but
  tool-calling-incompatible model here) broke the agent's structured
  QueryPlan output with a real pydantic_ai ValidationError, surfaced to
  callers as a 500 - routing needs schema-compliance, not just a smaller
  model
- Add services/rag_api/rag_api/metrics.py: five module-level
  prometheus_client collectors (rag_e2e_latency_seconds,
  rag_stage_latency_seconds by stage, rag_cache_requests_total by result,
  rag_guardrail_blocks_total by guardrail, rag_feedback_total by helpful),
  exposed via a new GET /metrics endpoint
- Add POST /feedback: persists a FeedbackEvent (server-generated
  feedback_id/timestamp) via the new providers.DynamoDbFeedbackRepository
  into the already-provisioned feedback_events DynamoDB table.
  RAGAnswer gained answer_id (generated once per answer_question call) so
  a caller can reference the exact answer a feedback submission is about
- Replace the infra/grafana placeholder dashboard with five real panels
  (e2e latency p50/p95, per-stage latency p95, cache hit ratio, guardrail
  block rate, feedback acceptance rate) and pin the Prometheus datasource
  to a fixed uid so the dashboard JSON can reference it reliably
- Add 8 new tests (102 total): InMemoryTTLCache/CachingRetrievalClient
  unit tests (ttl expiry, lru eviction, role-sensitive cache keys),
  query-rewrite model-routing default/override tests, and /feedback +
  /metrics endpoint tests
- Complete docs/03-phase3-eval-guardrails-observability.md (Phase 3B
  sections) and docs/commits/stage-4.md

Verified end-to-end against live Ollama (qwen3:8b, CPU) + Qdrant +
DynamoDB + Prometheus + Grafana: a cold /query call took 88s total with
generation_ms (86.4s) dominating by two orders of magnitude over
retrieval_ms (7ms) and citation_build_ms (1.6s) - the project's under-3s
target is not reachable against CPU-only 8B-model decoding regardless of
retrieval optimization. The same question repeated went from
retrieval_ms 38743 (cache miss, a real query-rewrite LLM call included)
to retrieval_ms 4.89 (cache hit) on the very next request. Prometheus
showed both scrape targets up and real counter values; Grafana's
dashboard returned all five real panels with a live, non-empty PromQL
result through its own datasource proxy. A real /feedback submission
landed in DynamoDB with the correct answer_id linkage.

Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>
```

## Addendum: generation-failure graceful degradation

This commit's diff actually includes one more fix not mentioned in the message
above: hardening `rag_api` so the default generation model (`qwen3:8b`)
occasionally violating the `AgentAnswer` schema (e.g. responding with an
`error` field instead of `answer`) degrades gracefully instead of propagating
an unhandled `500` (`pydantic_ai.exceptions.OutputRetriesExceeded`). This was
found and fixed in the same working-tree session as the rest of Stage 4, just
after this message was drafted, so it rode along into the same commit without
the message being updated to mention it. See `docs/03-...md` §17 for the full
writeup, and `CLAUDE.md`'s "Current status" for the short version. Recorded
here for the record rather than amending the already-pushed commit.
