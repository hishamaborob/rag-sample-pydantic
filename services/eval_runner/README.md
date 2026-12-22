# services/eval_runner

Golden-set evaluation harness (`data/golden_set.jsonl`, 52 cases): retrieval Recall@K/MRR against `mcp_retrieval_server` directly, plus the RAG Triad (Context Relevance, Faithfulness, Answer Relevance) against a running `rag_api`, with optional Langfuse score logging.

```bash
uv run eval                                   # retrieval-only (Recall@K, MRR)
uv run eval --limit 5                         # same, but only 5 cases spread across the corpus — fast local check
uv run eval --with-generation                 # + RAG Triad against a running rag-api
USE_MOCK_LLM=true EMBEDDING_PROVIDER=offline uv run eval   # no-daemon path
```

If `Recall@K`/`MRR` come back as `0.000` across every case, the corpus probably hasn't been ingested into this environment yet (or Qdrant/DynamoDB got reset) — run `uv run ingest --source data/sample_docs --strategy structure_aware --embedding-provider ollama` first.

See [`docs/03-phase3-eval-guardrails-observability.md`](../../docs/03-phase3-eval-guardrails-observability.md).
