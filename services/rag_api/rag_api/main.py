"""FastAPI app.

    uv run rag-api

`create_app` takes already-built dependencies and is what tests use
(injecting a TestModel agent and a fake RetrievalClient, no subprocess).
`main()` builds the real dependencies — including spawning
mcp_retrieval_server as a subprocess — and is what actually runs the service.
"""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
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
from providers import (
    DynamoDbFeedbackRepository,
    InMemoryTTLCache,
    Settings,
    build_dynamo_resource,
    build_prompt_provider,
    configure_tracing,
    connect_stdio,
    flush_tracing,
)
from providers import build_pydantic_ai_model as build_model
from pydantic import BaseModel, Field
from pydantic_ai import Agent

from .agent import AgentAnswer, AgentDeps, answer_question, build_orchestrator_agent
from .caching import CachingRetrievalClient
from .metrics import FEEDBACK_TOTAL


class QueryRequest(BaseModel):
    query: str
    user_id: str
    role: Role
    # None => Settings.retrieval_top_k. Same bounds as RetrievalRequest.top_k.
    top_k: int | None = Field(default=None, ge=1, le=50)


class FeedbackRequest(BaseModel):
    query: str
    answer_id: str
    helpful: bool
    user_id: str


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    yield
    # uvicorn re-raises SIGTERM after shutdown, which skips atexit handlers.
    await asyncio.to_thread(flush_tracing)


def create_app(
    agent: Agent[AgentDeps, AgentAnswer],
    retrieval_client: RetrievalClient,
    feedback_repo: FeedbackRepository,
    settings: Settings | None = None,
) -> FastAPI:
    settings = settings or Settings()
    app = FastAPI(title="RAG API", lifespan=_lifespan)

    # apps/web (Vite dev server, default localhost:5173) is the only
    # browser client — origins are configurable since a deployed build
    # would be served from somewhere else entirely.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins_list,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.post("/query", response_model=RAGAnswer)
    async def query(request: QueryRequest) -> RAGAnswer:
        access = AccessContext(user_id=request.user_id, role=request.role)
        return await answer_question(
            agent,
            request.query,
            access,
            retrieval_client,
            top_k=settings.retrieval_top_k if request.top_k is None else request.top_k,
            max_citations=settings.max_citations,
            trace_content=settings.langfuse_trace_content,
        )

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


def _tracing_status(settings: Settings, *, enabled: bool) -> str:
    if enabled:
        return f"Langfuse tracing: on ({settings.langfuse_host})"
    return (
        "Langfuse tracing: off (LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY not set; "
        "to turn it on, copy .env.example to .env and restart)"
    )


def main() -> None:
    import uvicorn

    settings = Settings()
    print(_tracing_status(settings, enabled=configure_tracing(settings, "rag-api")), flush=True)

    async def run() -> None:
        async with connect_stdio() as retrieval_client:
            cache = InMemoryTTLCache(
                ttl_seconds=settings.retrieval_cache_ttl_seconds,
                max_size=settings.retrieval_cache_max_size,
            )
            cached_client = CachingRetrievalClient(retrieval_client, cache)
            agent = build_orchestrator_agent(
                build_model(
                    use_mock=settings.use_mock_llm,
                    base_url=settings.ollama_base_url,
                    model_name=settings.ollama_generation_model,
                ),
                build_prompt_provider(settings),
                output_retries=settings.generation_output_retries,
            )
            dynamo = build_dynamo_resource(settings)
            feedback_repo = DynamoDbFeedbackRepository(dynamo.Table("feedback_events"))
            app = create_app(agent, cached_client, feedback_repo, settings)
            config = uvicorn.Config(
                app,
                host=settings.rag_api_host,
                port=settings.rag_api_port,
                log_level=settings.log_level.lower(),
            )
            await uvicorn.Server(config).serve()

    asyncio.run(run())


if __name__ == "__main__":
    main()
