import type { FeedbackRequest, QueryRequest, RAGAnswer } from "./types";

const BASE_URL = import.meta.env.VITE_RAG_API_URL ?? "http://localhost:8001";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const response = await fetch(`${BASE_URL}${path}`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    const detail = await response.text();
    throw new ApiError(
      `${path} failed with ${response.status}: ${detail}`,
      response.status,
    );
  }
  return (await response.json()) as T;
}

export function submitQuery(request: QueryRequest): Promise<RAGAnswer> {
  return postJson<RAGAnswer>("/query", request);
}

export function submitFeedback(
  request: FeedbackRequest,
): Promise<{ feedback_id: string }> {
  return postJson<{ feedback_id: string }>("/feedback", request);
}
