# services/ingestion_governance

Loads `data/sample_docs/`, audits for duplicates/stale versions (hash-diff + front-matter status), resolves ACL roles, chunks via a pluggable strategy (`fixed` / `structure_aware` / `sentence_window`), embeds, and writes manifests to DynamoDB + ACL-tagged vectors to Qdrant.

```bash
uv run ingest --source data/sample_docs --strategy structure_aware --embedding-provider offline
```

Depends only on `rag-contracts` Protocols and `rag-providers` adapters — see [`docs/01-phase1-data-governance.md`](../../docs/01-phase1-data-governance.md) for the concepts and design trade-offs, and [`docs/00-architecture.md`](../../docs/00-architecture.md) for how this fits the rest of the system.
