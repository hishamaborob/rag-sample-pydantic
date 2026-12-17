# packages/providers

Concrete adapters implementing the `rag-contracts` Protocols — introduced in Stage 1 because `services/ingestion_governance` needs a real `EmbeddingProvider` and storage adapters to write to Qdrant/DynamoDB. Reused by later stages instead of duplicated per-service.

- `providers.embeddings.ollama.OllamaEmbeddingProvider` — the normal local-dev path (`embeddinggemma` via Ollama).
- `providers.embeddings.offline.FastEmbedEmbeddingProvider` — no-daemon fallback (`fastembed`, CPU-only ONNX), used by the test suite.
- `providers.storage.dynamodb.{DynamoDbDocumentRepository, DynamoDbChunkRepository}` — DynamoDB Local adapters.
- `providers.storage.qdrant_store.QdrantVectorStore` — Qdrant adapter with pre-retrieval ACL filtering baked into `search()`.

See [`docs/01-phase1-data-governance.md`](../../docs/01-phase1-data-governance.md) §6 for why this package exists ahead of Stage 2.
