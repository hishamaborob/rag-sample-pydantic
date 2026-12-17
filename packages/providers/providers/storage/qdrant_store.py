"""Qdrant-backed VectorStore — hybrid dense+sparse index with pre-retrieval ACL filtering.

The ACL filter is built into `query_filter`/`Prefetch.filter`, so restricted
chunks are excluded from the HNSW/sparse search itself rather than filtered
out of the results afterward (see docs/00-architecture.md §3 for why that
distinction matters).

The collection uses two named vectors per point: "dense" (cosine, from an
EmbeddingProvider) and "sparse" (BM25-style, from a SparseEmbeddingProvider).
Passing a sparse vector to `upsert`/`search` is optional — omitting it keeps
Stage 1's dense-only behavior; providing it on both sides enables hybrid
search, fused with Reciprocal Rank Fusion (RRF).
"""

from __future__ import annotations

import uuid
from typing import Any

from contracts import AccessContext, ChunkRecord, RetrievedChunk, SparseVector
from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as qmodels

_DENSE_VECTOR_NAME = "dense"
_SPARSE_VECTOR_NAME = "sparse"
_PREFETCH_MULTIPLIER = 4  # each prefetch branch over-fetches vs. top_k, so RRF has enough to fuse


class QdrantVectorStore:
    def __init__(self, client: AsyncQdrantClient, collection_name: str, vector_size: int) -> None:
        self._client = client
        self._collection_name = collection_name
        self._vector_size = vector_size
        self._collection_ready = False

    async def upsert(
        self,
        chunks: list[ChunkRecord],
        dense_vectors: list[list[float]],
        sparse_vectors: list[SparseVector] | None = None,
    ) -> None:
        await self._ensure_collection()
        sparse_vector_list: list[SparseVector | None] = (
            list(sparse_vectors) if sparse_vectors is not None else [None] * len(chunks)
        )
        points = [
            qmodels.PointStruct(
                id=_point_id(chunk.chunk_id),
                vector=_point_vector(dense_vector, sparse_vector),
                payload=chunk.model_dump(mode="json"),
            )
            for chunk, dense_vector, sparse_vector in zip(
                chunks, dense_vectors, sparse_vector_list, strict=True
            )
        ]
        if points:
            await self._client.upsert(collection_name=self._collection_name, points=points)

    async def search(
        self,
        dense_vector: list[float],
        access: AccessContext,
        top_k: int,
        sparse_vector: SparseVector | None = None,
    ) -> list[RetrievedChunk]:
        await self._ensure_collection()
        acl_filter = _acl_filter(access)

        if sparse_vector is None:
            response = await self._client.query_points(
                collection_name=self._collection_name,
                query=dense_vector,
                using=_DENSE_VECTOR_NAME,
                query_filter=acl_filter,
                limit=top_k,
                with_payload=True,
            )
            return [
                _to_retrieved_chunk(point, dense_score=point.score) for point in response.points
            ]

        prefetch_limit = top_k * _PREFETCH_MULTIPLIER
        response = await self._client.query_points(
            collection_name=self._collection_name,
            prefetch=[
                qmodels.Prefetch(
                    query=dense_vector,
                    using=_DENSE_VECTOR_NAME,
                    filter=acl_filter,
                    limit=prefetch_limit,
                ),
                qmodels.Prefetch(
                    query=qmodels.SparseVector(
                        indices=sparse_vector.indices, values=sparse_vector.values
                    ),
                    using=_SPARSE_VECTOR_NAME,
                    filter=acl_filter,
                    limit=prefetch_limit,
                ),
            ],
            query=qmodels.FusionQuery(fusion=qmodels.Fusion.RRF),
            limit=top_k,
            with_payload=True,
        )
        return [_to_retrieved_chunk(point, dense_score=point.score) for point in response.points]

    async def delete_by_doc(self, doc_id: str) -> None:
        await self._ensure_collection()
        await self._client.delete(
            collection_name=self._collection_name,
            points_selector=qmodels.FilterSelector(
                filter=qmodels.Filter(
                    must=[
                        qmodels.FieldCondition(
                            key="doc_id", match=qmodels.MatchValue(value=doc_id)
                        )
                    ]
                )
            ),
        )

    async def _ensure_collection(self) -> None:
        if self._collection_ready:
            return
        if not await self._client.collection_exists(self._collection_name):
            await self._client.create_collection(
                collection_name=self._collection_name,
                vectors_config={
                    _DENSE_VECTOR_NAME: qmodels.VectorParams(
                        size=self._vector_size, distance=qmodels.Distance.COSINE
                    )
                },
                sparse_vectors_config={_SPARSE_VECTOR_NAME: qmodels.SparseVectorParams()},
            )
        else:
            await self._check_dimension_matches_existing_collection()
        self._collection_ready = True

    async def _check_dimension_matches_existing_collection(self) -> None:
        info = await self._client.get_collection(self._collection_name)
        existing = info.config.params.vectors
        existing_size: int | None
        if isinstance(existing, dict):
            dense_params = existing.get(_DENSE_VECTOR_NAME)
            existing_size = dense_params.size if dense_params is not None else None
        else:
            existing_size = existing.size if existing is not None else None
        if existing_size is not None and existing_size != self._vector_size:
            raise ValueError(
                f"Collection '{self._collection_name}' was built with {existing_size}-dim "
                f"dense vectors, but the active EmbeddingProvider produces "
                f"{self._vector_size}-dim vectors. This happens when the collection was "
                f"last ingested with a different --embedding-provider than the one the "
                f"querying service is configured to use. Re-ingest with the matching "
                f"provider (e.g. `uv run ingest --embedding-provider ollama`) or delete "
                f"the collection and start fresh."
            )


def _acl_filter(access: AccessContext) -> qmodels.Filter:
    # "public" is visible to every role, not only to users whose own role is
    # literally "public" — so the filter matches either the caller's role or
    # the public marker, applied inside the search itself (pre-retrieval).
    return qmodels.Filter(
        must=[
            qmodels.FieldCondition(
                key="acl_roles", match=qmodels.MatchAny(any=[str(access.role), "public"])
            )
        ]
    )


def _point_vector(dense_vector: list[float], sparse_vector: SparseVector | None) -> dict[str, Any]:
    vector: dict[str, Any] = {_DENSE_VECTOR_NAME: dense_vector}
    if sparse_vector is not None:
        vector[_SPARSE_VECTOR_NAME] = qmodels.SparseVector(
            indices=sparse_vector.indices, values=sparse_vector.values
        )
    return vector


def _to_retrieved_chunk(point: qmodels.ScoredPoint, dense_score: float) -> RetrievedChunk:
    return RetrievedChunk(chunk=ChunkRecord.model_validate(point.payload), dense_score=dense_score)


def _point_id(chunk_id: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, chunk_id))
