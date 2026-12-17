"""Ingestion CLI — wires concrete adapters to the IngestionPipeline.

    uv run ingest --source data/sample_docs --strategy structure_aware
    uv run ingest --source data/sample_docs --embedding-provider offline

This is the only module in this service allowed to import boto3,
qdrant-client, or an embedding adapter directly.
"""

from __future__ import annotations

import argparse
import asyncio
import os
from pathlib import Path

import boto3
from contracts import EmbeddingProvider
from providers import (
    DynamoDbChunkRepository,
    DynamoDbDocumentRepository,
    FastEmbedEmbeddingProvider,
    FastEmbedSparseEmbeddingProvider,
    OllamaEmbeddingProvider,
    QdrantVectorStore,
)
from qdrant_client import AsyncQdrantClient

from .auditor import DuplicateAuditor
from .chunkers import FixedSizeChunker, SentenceWindowChunker, StructureAwareChunker
from .pipeline import IngestionPipeline

_CHUNKERS = {
    "fixed": FixedSizeChunker,
    "structure_aware": StructureAwareChunker,
    "sentence_window": SentenceWindowChunker,
}


def build_pipeline(strategy: str, embedding_provider_name: str) -> IngestionPipeline:
    dynamo = boto3.resource(
        "dynamodb",
        endpoint_url=os.environ.get("DYNAMODB_ENDPOINT_URL", "http://localhost:8000"),
        region_name=os.environ.get("AWS_REGION", "us-east-1"),
        aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID", "local"),
        aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY", "local"),
    )
    document_repo = DynamoDbDocumentRepository(dynamo.Table("documents"))
    chunk_repo = DynamoDbChunkRepository(dynamo.Table("chunks"))

    embedding_provider: EmbeddingProvider
    if embedding_provider_name == "ollama":
        embedding_provider = OllamaEmbeddingProvider(
            base_url=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434"),
            model=os.environ.get("OLLAMA_EMBEDDING_MODEL", "embeddinggemma"),
        )
    else:
        embedding_provider = FastEmbedEmbeddingProvider()

    qdrant_client = AsyncQdrantClient(url=os.environ.get("QDRANT_URL", "http://localhost:6333"))
    vector_store = QdrantVectorStore(
        qdrant_client, collection_name="chunks", vector_size=embedding_provider.dimension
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
    parser = argparse.ArgumentParser(description="Ingest data/sample_docs into DynamoDB + Qdrant.")
    parser.add_argument("--source", type=Path, default=Path("data/sample_docs"))
    parser.add_argument("--strategy", choices=sorted(_CHUNKERS), default="structure_aware")
    parser.add_argument("--embedding-provider", choices=["ollama", "offline"], default="ollama")
    args = parser.parse_args()

    pipeline = build_pipeline(args.strategy, args.embedding_provider)
    outcomes = asyncio.run(pipeline.ingest_path(args.source))

    for outcome in outcomes:
        print(
            f"[{outcome.action}] {outcome.doc_id} ({outcome.chunk_count} chunks) — {outcome.reason}"
        )
    print(f"\n{len(outcomes)} documents processed.")


if __name__ == "__main__":
    main()
