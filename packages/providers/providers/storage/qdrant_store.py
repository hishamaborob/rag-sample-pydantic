"""Qdrant-backed VectorStore — dense index with pre-retrieval ACL filtering.

The ACL filter is built into the `query_filter` passed to `query_points`, so
restricted chunks are excluded from the HNSW search itself rather than
filtered out of the results afterward (see docs/00-architecture.md §3 for
why that distinction matters). Hybrid dense+sparse scoring is added in
Stage 2 — this adapter only needs to prove dense search + ACL isolation for
Stage 1's ingestion tests.
"""

from __future__ import annotations

import uuid

from contracts import AccessContext, ChunkRecord, RetrievedChunk
from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models as qmodels


class QdrantVectorStore:
    def __init__(self, client: AsyncQdrantClient, collection_name: str, vector_size: int) -> None:
        self._client = client
        self._collection_name = collection_name
        self._vector_size = vector_size
        self._collection_ready = False

    async def upsert(self, chunks: list[ChunkRecord], vectors: list[list[float]]) -> None:
        await self._ensure_collection()
        points = [
            qmodels.PointStruct(
                id=_point_id(chunk.chunk_id),
                vector=vector,
                payload=chunk.model_dump(mode="json"),
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        if points:
            await self._client.upsert(collection_name=self._collection_name, points=points)

    async def search(
        self,
        query_vector: list[float],
        access: AccessContext,
        top_k: int,
    ) -> list[RetrievedChunk]:
        await self._ensure_collection()
        # "public" is visible to every role, not only to users whose own role is
        # literally "public" — so the filter matches either the caller's role or
        # the public marker, applied inside the search itself (pre-retrieval).
        acl_filter = qmodels.Filter(
            must=[
                qmodels.FieldCondition(
                    key="acl_roles", match=qmodels.MatchAny(any=[str(access.role), "public"])
                )
            ]
        )
        response = await self._client.query_points(
            collection_name=self._collection_name,
            query=query_vector,
            query_filter=acl_filter,
            limit=top_k,
            with_payload=True,
        )
        return [
            RetrievedChunk(chunk=ChunkRecord.model_validate(point.payload), dense_score=point.score)
            for point in response.points
        ]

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
                vectors_config=qmodels.VectorParams(
                    size=self._vector_size, distance=qmodels.Distance.COSINE
                ),
            )
        self._collection_ready = True


def _point_id(chunk_id: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, chunk_id))
