"""DynamoDB-backed DocumentRepository / ChunkRepository adapters.

Both wrap a boto3 `Table` resource injected by the caller (see
`services/ingestion_governance/cli.py` for how it's constructed against
DynamoDB Local). Scans used by `list_by_status` are fine at this project's
sample-dataset scale; a production system would add a status GSI instead.
"""

from __future__ import annotations

from typing import Any

from contracts import DocumentRecord, DocumentStatus
from contracts.models import ChunkRecord, FeedbackEvent


class DynamoDbDocumentRepository:
    def __init__(self, table: Any) -> None:
        self._table = table

    async def get(self, doc_id: str) -> DocumentRecord | None:
        response = self._table.get_item(Key={"doc_id": doc_id})
        item = response.get("Item")
        return DocumentRecord.model_validate(item) if item else None

    async def get_by_hash(self, content_hash: str) -> DocumentRecord | None:
        response = self._table.query(
            IndexName="content_hash-index",
            KeyConditionExpression="content_hash = :h",
            ExpressionAttributeValues={":h": content_hash},
            Limit=1,
        )
        items = response.get("Items", [])
        return DocumentRecord.model_validate(items[0]) if items else None

    async def put(self, document: DocumentRecord) -> None:
        self._table.put_item(Item=document.model_dump(mode="json"))

    async def list_by_status(self, status: DocumentStatus) -> list[DocumentRecord]:
        response = self._table.scan(
            FilterExpression="#s = :status",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":status": status},
        )
        return [DocumentRecord.model_validate(item) for item in response.get("Items", [])]

    async def list_all(self) -> list[DocumentRecord]:
        response = self._table.scan()
        return [DocumentRecord.model_validate(item) for item in response.get("Items", [])]

    async def delete(self, doc_id: str) -> None:
        self._table.delete_item(Key={"doc_id": doc_id})


class DynamoDbChunkRepository:
    def __init__(self, table: Any) -> None:
        self._table = table

    async def put_many(self, chunks: list[ChunkRecord]) -> None:
        with self._table.batch_writer() as batch:
            for chunk in chunks:
                batch.put_item(Item=chunk.model_dump(mode="json"))

    async def list_by_doc(self, doc_id: str) -> list[ChunkRecord]:
        response = self._table.query(
            IndexName="doc_id-index",
            KeyConditionExpression="doc_id = :d",
            ExpressionAttributeValues={":d": doc_id},
        )
        return [ChunkRecord.model_validate(item) for item in response.get("Items", [])]

    async def delete_by_doc(self, doc_id: str) -> None:
        existing = await self.list_by_doc(doc_id)
        if not existing:
            return
        with self._table.batch_writer() as batch:
            for chunk in existing:
                batch.delete_item(Key={"chunk_id": chunk.chunk_id})


class DynamoDbFeedbackRepository:
    def __init__(self, table: Any) -> None:
        self._table = table

    async def put(self, event: FeedbackEvent) -> None:
        self._table.put_item(Item=event.model_dump(mode="json"))
