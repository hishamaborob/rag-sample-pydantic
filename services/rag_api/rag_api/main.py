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

from contracts import AccessContext, RAGAnswer, RetrievalClient, Role
from fastapi import FastAPI
from providers import build_pydantic_ai_model as build_model
from providers import connect_stdio
from pydantic import BaseModel
from pydantic_ai import Agent

from .agent import AgentAnswer, AgentDeps, answer_question, build_orchestrator_agent


class QueryRequest(BaseModel):
    query: str
    user_id: str
    role: Role
    top_k: int = 8


def _use_mock() -> bool:
    return os.environ.get("USE_MOCK_LLM", "false").lower() == "true"


def create_app(
    agent: Agent[AgentDeps, AgentAnswer], retrieval_client: RetrievalClient
) -> FastAPI:
    app = FastAPI(title="RAG API")

    @app.post("/query", response_model=RAGAnswer)
    async def query(request: QueryRequest) -> RAGAnswer:
        access = AccessContext(user_id=request.user_id, role=request.role)
        return await answer_question(agent, request.query, access, retrieval_client)

    return app


def main() -> None:
    import uvicorn

    async def run() -> None:
        async with connect_stdio() as retrieval_client:
            agent = build_orchestrator_agent(
                build_model(
                    use_mock=_use_mock(),
                    base_url=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434"),
                    model_name=os.environ.get("OLLAMA_GENERATION_MODEL", "qwen3:8b"),
                )
            )
            app = create_app(agent, retrieval_client)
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
