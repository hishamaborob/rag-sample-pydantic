"""Shared Pydantic v2 data contracts for the RAG sample project.

Every service (ingestion, MCP retrieval server, rag_api, eval_runner) passes
data across its boundaries using these models — never ad-hoc dicts. This is
what lets chunkers, vector stores, and providers be swapped without services
having to agree on anything beyond this module.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Role = Literal["public", "employee", "hr", "finance", "engineering"]
ChunkStrategy = Literal["fixed", "structure_aware", "sentence_window"]
DocumentStatus = Literal["active", "superseded", "duplicate"]


class AccessContext(BaseModel):
    """Who is asking — drives pre-retrieval ACL filtering in Qdrant."""

    model_config = ConfigDict(frozen=True)

    user_id: str
    role: Role


class DocumentRecord(BaseModel):
    """Manifest entry stored in DynamoDB; one row per source file."""

    model_config = ConfigDict(frozen=True)

    doc_id: str
    source_path: str
    content_hash: str
    version: int = 1
    acl_roles: list[Role]
    status: DocumentStatus = "active"
    superseded_by: str | None = None
    updated_at: datetime


class ChunkRecord(BaseModel):
    """A chunk of a document, with the ACL it inherits for payload filtering."""

    model_config = ConfigDict(frozen=True)

    chunk_id: str
    doc_id: str
    text: str
    chunk_strategy: ChunkStrategy
    acl_roles: list[Role]
    section_path: str | None = None
    token_count: int = Field(ge=0)


class RetrievalRequest(BaseModel):
    """Input to the MCP `search_knowledge_base` tool."""

    query: str
    access: AccessContext
    top_k: int = Field(default=8, ge=1, le=50)
    use_hybrid: bool = True


class SparseVector(BaseModel):
    """BM25-style sparse vector for hybrid dense+sparse search in Qdrant."""

    indices: list[int]
    values: list[float]


class RetrievedChunk(BaseModel):
    """A scored chunk coming back from hybrid search / reranking."""

    chunk: ChunkRecord
    dense_score: float
    sparse_score: float | None = None
    rerank_score: float | None = None


class Citation(BaseModel):
    """What the RAG answer points back to, surfaced in the UI."""

    doc_id: str
    chunk_id: str
    source_path: str
    snippet: str


class RAGAnswer(BaseModel):
    """Final structured output of the rag_api orchestrator agent.

    `answer_id` is generated per-request (see `rag_api.agent.answer_question`)
    so the UI can reference it when submitting `/feedback` for this exact
    answer.
    """

    answer_id: str
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    guardrail_flags: list[str] = Field(default_factory=list)
    latency_ms: dict[str, float] = Field(default_factory=dict)


class EvalCase(BaseModel):
    """One row of the golden set used by services/eval_runner."""

    case_id: str
    question: str
    expected_chunk_ids: list[str]
    expected_answer: str
    role: Role


class FeedbackEvent(BaseModel):
    """Yes/No feedback submitted from the UI, persisted to DynamoDB."""

    feedback_id: str
    query: str
    answer_id: str
    helpful: bool
    user_id: str
    timestamp: datetime
