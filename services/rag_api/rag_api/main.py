"""FastAPI app.

    uv run rag-api

`create_app` takes already-built dependencies and is what tests use
(injecting a TestModel agent and a fake RetrievalClient, no subprocess).
`main()` builds the real dependencies — including spawning
mcp_retrieval_server as a subprocess — and is what actually runs the service.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from datetime import UTC, datetime

from contracts import (
    AccessContext,
    FeedbackEvent,
    FeedbackRepository,
    RAGAnswer,
    RetrievalClient,
    Role,
)
from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from providers import DynamoDbFeedbackRepository, InMemoryTTLCache, connect_stdio
from providers import build_pydantic_ai_model as build_model
from pydantic import BaseModel
from pydantic_ai import Agent

from .agent import AgentAnswer, AgentDeps, answer_question, build_orchestrator_agent
from .caching import CachingRetrievalClient
from .metrics import FEEDBACK_TOTAL


class QueryRequest(BaseModel):
    query: str
    user_id: str
    role: Role
    top_k: int = 8


class FeedbackRequest(BaseModel):
    query: str
    answer_id: str
    helpful: bool
    user_id: str


def _use_mock() -> bool:
    return os.environ.get("USE_MOCK_LLM", "false").lower() == "true"


def create_app(
    agent: Agent[AgentDeps, AgentAnswer],
    retrieval_client: RetrievalClient,
    feedback_repo: FeedbackRepository,
) -> FastAPI:
    app = FastAPI(title="RAG API")

    # apps/web (Vite dev server, default localhost:5173) is the only
    # browser client — origins are configurable since a deployed build
    # would be served from somewhere else entirely.
    allowed_origins = [
        origin.strip()
        for origin in os.environ.get(
            "CORS_ALLOWED_ORIGINS", "http://localhost:5173"
        ).split(",")
        if origin.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.post("/query", response_model=RAGAnswer)
    async def query(request: QueryRequest) -> RAGAnswer:
        access = AccessContext(user_id=request.user_id, role=request.role)
        return await answer_question(agent, request.query, access, retrieval_client)

    @app.post("/feedback", status_code=201)
    async def feedback(request: FeedbackRequest) -> dict[str, str]:
        event = FeedbackEvent(
            feedback_id=uuid.uuid4().hex,
            query=request.query,
            answer_id=request.answer_id,
            helpful=request.helpful,
            user_id=request.user_id,
            timestamp=datetime.now(UTC),
        )
        await feedback_repo.put(event)
        FEEDBACK_TOTAL.labels(helpful=str(request.helpful).lower()).inc()
        return {"feedback_id": event.feedback_id}

    @app.get("/metrics")
    async def metrics() -> Response:
        return PlainTextResponse(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


def main() -> None:
    import boto3
    import uvicorn

    async def run() -> None:
        async with connect_stdio() as retrieval_client:
            cache = InMemoryTTLCache(
                ttl_seconds=float(os.environ.get("RETRIEVAL_CACHE_TTL_SECONDS", "300")),
                max_size=int(os.environ.get("RETRIEVAL_CACHE_MAX_SIZE", "256")),
            )
            cached_client = CachingRetrievalClient(retrieval_client, cache)
            agent = build_orchestrator_agent(
                build_model(
                    use_mock=_use_mock(),
                    base_url=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434"),
                    model_name=os.environ.get("OLLAMA_GENERATION_MODEL", "qwen3:8b"),
                )
            )
            dynamo = boto3.resource(
                "dynamodb",
                endpoint_url=os.environ.get("DYNAMODB_ENDPOINT_URL", "http://localhost:8000"),
                region_name=os.environ.get("AWS_REGION", "us-east-1"),
                aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID", "local"),
                aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY", "local"),
            )
            feedback_repo = DynamoDbFeedbackRepository(dynamo.Table("feedback_events"))
            app = create_app(agent, cached_client, feedback_repo)
            config = uvicorn.Config(
                app,
                host=os.environ.get("RAG_API_HOST", "0.0.0.0"),
                port=int(os.environ.get("RAG_API_PORT", "8001")),
                log_level=os.environ.get("LOG_LEVEL", "info").lower(),
            )
            await uvicorn.Server(config).serve()

    asyncio.run(run())


if __name__ == "__main__":
    main()
