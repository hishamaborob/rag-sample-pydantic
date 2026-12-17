"""Create local DynamoDB tables for the RAG sample project.

Run against DynamoDB Local (see infra/docker-compose.yml):

    uv run --group infra python infra/dynamodb/bootstrap_tables.py

Idempotent — skips any table that already exists.
"""

from __future__ import annotations

import os

import boto3
from botocore.exceptions import ClientError
from dotenv import load_dotenv

load_dotenv()

ENDPOINT_URL = os.getenv("DYNAMODB_ENDPOINT_URL", "http://localhost:8000")
REGION = os.getenv("AWS_REGION", "us-east-1")

TABLE_DEFINITIONS: list[dict] = [
    {
        # One row per ingested source file: content hash, ACL roles, status.
        "TableName": "documents",
        "KeySchema": [{"AttributeName": "doc_id", "KeyType": "HASH"}],
        "AttributeDefinitions": [
            {"AttributeName": "doc_id", "AttributeType": "S"},
            {"AttributeName": "content_hash", "AttributeType": "S"},
        ],
        "GlobalSecondaryIndexes": [
            {
                "IndexName": "content_hash-index",
                "KeySchema": [{"AttributeName": "content_hash", "KeyType": "HASH"}],
                "Projection": {"ProjectionType": "ALL"},
                "ProvisionedThroughput": {"ReadCapacityUnits": 5, "WriteCapacityUnits": 5},
            }
        ],
        "ProvisionedThroughput": {"ReadCapacityUnits": 5, "WriteCapacityUnits": 5},
    },
    {
        # Chunk metadata; vectors themselves live in Qdrant, not here.
        "TableName": "chunks",
        "KeySchema": [{"AttributeName": "chunk_id", "KeyType": "HASH"}],
        "AttributeDefinitions": [
            {"AttributeName": "chunk_id", "AttributeType": "S"},
            {"AttributeName": "doc_id", "AttributeType": "S"},
        ],
        "GlobalSecondaryIndexes": [
            {
                "IndexName": "doc_id-index",
                "KeySchema": [{"AttributeName": "doc_id", "KeyType": "HASH"}],
                "Projection": {"ProjectionType": "ALL"},
                "ProvisionedThroughput": {"ReadCapacityUnits": 5, "WriteCapacityUnits": 5},
            }
        ],
        "ProvisionedThroughput": {"ReadCapacityUnits": 5, "WriteCapacityUnits": 5},
    },
    {
        # Yes/No feedback events submitted from apps/web.
        "TableName": "feedback_events",
        "KeySchema": [{"AttributeName": "feedback_id", "KeyType": "HASH"}],
        "AttributeDefinitions": [{"AttributeName": "feedback_id", "AttributeType": "S"}],
        "ProvisionedThroughput": {"ReadCapacityUnits": 5, "WriteCapacityUnits": 5},
    },
]


def bootstrap() -> None:
    client = boto3.client(
        "dynamodb",
        endpoint_url=ENDPOINT_URL,
        region_name=REGION,
        aws_access_key_id="local",
        aws_secret_access_key="local",
    )
    existing = set(client.list_tables()["TableNames"])

    for definition in TABLE_DEFINITIONS:
        name = definition["TableName"]
        if name in existing:
            print(f"[skip] table '{name}' already exists")
            continue
        try:
            client.create_table(**definition)
            client.get_waiter("table_exists").wait(TableName=name)
            print(f"[created] table '{name}'")
        except ClientError as exc:
            raise RuntimeError(f"failed to create table '{name}'") from exc


if __name__ == "__main__":
    bootstrap()
