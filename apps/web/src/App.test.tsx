import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import * as api from "./api";

describe("App", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("submits a query and renders the answer, citations, and latency breakdown", async () => {
    vi.spyOn(api, "submitQuery").mockResolvedValue({
      answer_id: "a1",
      answer: "Remote employees must use the corporate VPN.",
      citations: [
        {
          doc_id: "hr--remote_work_policy",
          chunk_id: "hr--remote_work_policy-struct-5",
          source_path: "hr/remote_work_policy.md",
          snippet: "Corporate VPN used for any access to internal systems.",
        },
      ],
      guardrail_flags: [],
      latency_ms: { retrieval_ms: 10, generation_ms: 20, total_ms: 30 },
    });

    const user = userEvent.setup();
    render(<App />);

    await user.type(
      screen.getByPlaceholderText(/ask acmecorp/i),
      "What is the VPN policy?",
    );
    await user.click(screen.getByRole("button", { name: /ask/i }));

    await waitFor(() => {
      expect(
        screen.getByText("Remote employees must use the corporate VPN."),
      ).toBeInTheDocument();
    });
    expect(screen.getByText(/hr\/remote_work_policy\.md/)).toBeInTheDocument();
    expect(screen.getByText(/total: 30\.0 ms/i)).toBeInTheDocument();
    expect(api.submitQuery).toHaveBeenCalledWith({
      query: "What is the VPN policy?",
      role: "employee",
      user_id: "demo-user",
    });
  });

  it("shows a guardrail banner when the answer carries guardrail_flags", async () => {
    vi.spyOn(api, "submitQuery").mockResolvedValue({
      answer_id: "a2",
      answer: "I wasn't able to generate a well-formed answer for that question.",
      citations: [],
      guardrail_flags: ["generation_validation_failed"],
      latency_ms: { total_ms: 5 },
    });

    const user = userEvent.setup();
    render(<App />);
    await user.type(screen.getByPlaceholderText(/ask acmecorp/i), "anything");
    await user.click(screen.getByRole("button", { name: /ask/i }));

    await waitFor(() => {
      expect(screen.getByText(/generation_validation_failed/)).toBeInTheDocument();
    });
  });

  it("shows an error message when the API call fails", async () => {
    vi.spyOn(api, "submitQuery").mockRejectedValue(
      new api.ApiError("/query failed with 500: boom", 500),
    );

    const user = userEvent.setup();
    render(<App />);
    await user.type(screen.getByPlaceholderText(/ask acmecorp/i), "anything");
    await user.click(screen.getByRole("button", { name: /ask/i }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(/failed with 500/i);
    });
  });
});
