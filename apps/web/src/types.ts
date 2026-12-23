// Mirrors packages/contracts/contracts/models.py and
// services/rag_api/rag_api/main.py's QueryRequest/FeedbackRequest. Kept
// hand-written rather than generated — the surface is small and stable,
// and a codegen step would be overkill for a thin demo client.

export type Role = "public" | "employee" | "hr" | "finance" | "engineering";

export const ROLES: Role[] = ["employee", "hr", "finance", "engineering"];

export interface Citation {
  doc_id: string;
  chunk_id: string;
  source_path: string;
  snippet: string;
}

export interface RAGAnswer {
  answer_id: string;
  answer: string;
  citations: Citation[];
  guardrail_flags: string[];
  latency_ms: Record<string, number>;
}

export interface QueryRequest {
  query: string;
  user_id: string;
  role: Role;
  top_k?: number;
}

export interface FeedbackRequest {
  query: string;
  answer_id: string;
  helpful: boolean;
  user_id: string;
}
