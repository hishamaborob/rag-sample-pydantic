import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, submitFeedback, submitQuery } from "./api";

describe("submitQuery", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("posts to /query and returns the parsed RAGAnswer", async () => {
    const fakeAnswer = {
      answer_id: "a1",
      answer: "The VPN policy requires MFA.",
      citations: [],
      guardrail_flags: [],
      latency_ms: { total_ms: 12.3 },
    };
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify(fakeAnswer), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const result = await submitQuery({
      query: "What is the VPN policy?",
      user_id: "u1",
      role: "employee",
    });

    expect(result).toEqual(fakeAnswer);
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/query"),
      expect.objectContaining({ method: "POST" }),
    );
  });

  it("throws ApiError with the status code on a non-2xx response", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response("Internal Server Error", { status: 500 }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(
      submitQuery({ query: "x", user_id: "u1", role: "employee" }),
    ).rejects.toSatisfy((err: unknown) => err instanceof ApiError && err.status === 500);
  });
});

describe("submitFeedback", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("posts to /feedback and returns the feedback id", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ feedback_id: "f1" }), { status: 201 }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const result = await submitFeedback({
      query: "x",
      answer_id: "a1",
      helpful: true,
      user_id: "u1",
    });

    expect(result).toEqual({ feedback_id: "f1" });
  });
});
