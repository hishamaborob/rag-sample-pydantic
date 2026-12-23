"""Ingestion CLI — wires concrete adapters to the IngestionPipeline.

    uv run ingest --source data/sample_docs --strategy structure_aware
    uv run ingest --source data/sample_docs --embedding-provider offline

This is the only module in this service allowed to build storage clients or
embedding adapters.
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from providers import (
    DynamoDbChunkRepository,
    DynamoDbDocumentRepository,
    FastEmbedSparseEmbeddingProvider,
    QdrantVectorStore,
    Settings,
    build_dynamo_resource,
    build_embedding_provider,
    build_qdrant_client,
)

from .auditor import DuplicateAuditor
from .chunkers import FixedSizeChunker, SentenceWindowChunker, StructureAwareChunker
from .pipeline import IngestionPipeline

_CHUNKERS = {
    "fixed": FixedSizeChunker,
    "structure_aware": StructureAwareChunker,
    "sentence_window": SentenceWindowChunker,
}


def build_pipeline(strategy: str, settings: Settings) -> IngestionPipeline:
    dynamo = build_dynamo_resource(settings)
    document_repo = DynamoDbDocumentRepository(dynamo.Table("documents"))
    chunk_repo = DynamoDbChunkRepository(dynamo.Table("chunks"))

    embedding_provider = build_embedding_provider(settings)
    vector_store = QdrantVectorStore(
        build_qdrant_client(settings),
        collection_name=settings.qdrant_collection,
        vector_size=embedding_provider.dimension,
    )

    return IngestionPipeline(
        document_repo=document_repo,
        chunk_repo=chunk_repo,
        vector_store=vector_store,
        embedding_provider=embedding_provider,
        chunker=_CHUNKERS[strategy](),
        auditor=DuplicateAuditor(document_repo),
        sparse_embedding_provider=FastEmbedSparseEmbeddingProvider(),
    )


def main() -> None:
    settings = Settings()
    parser = argparse.ArgumentParser(description="Ingest data/sample_docs into DynamoDB + Qdrant.")
    parser.add_argument("--source", type=Path, default=Path("data/sample_docs"))
    parser.add_argument("--strategy", choices=sorted(_CHUNKERS), default="structure_aware")
    parser.add_argument(
        "--embedding-provider",
        choices=["ollama", "offline"],
        default=settings.embedding_provider,
        help="Overrides EMBEDDING_PROVIDER, which search also uses: the two must match.",
    )
    args = parser.parse_args()

    settings = settings.model_copy(update={"embedding_provider": args.embedding_provider})
    pipeline = build_pipeline(args.strategy, settings)
    outcomes = asyncio.run(pipeline.ingest_path(args.source))

    for outcome in outcomes:
        print(
            f"[{outcome.action}] {outcome.doc_id} ({outcome.chunk_count} chunks) — {outcome.reason}"
        )
    print(f"\n{len(outcomes)} documents processed.")


if __name__ == "__main__":
    main()
