import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { LatencyWaterfall } from "./LatencyWaterfall";

describe("LatencyWaterfall", () => {
  it("renders a row per known stage present in latency_ms, scaled against total_ms", () => {
    render(
      <LatencyWaterfall
        latencyMs={{
          input_guardrail_ms: 1,
          retrieval_ms: 10,
          generation_ms: 89,
          agent_run_ms: 99,
          output_guardrail_ms: 0.1,
          citation_build_ms: 0.5,
          total_ms: 100,
        }}
      />,
    );

    expect(screen.getByText("Retrieval")).toBeInTheDocument();
    expect(screen.getByText("Generation")).toBeInTheDocument();
    expect(screen.getByText(/total: 100\.0 ms/i)).toBeInTheDocument();
  });

  it("renders nothing when latency_ms has no known stages", () => {
    const { container } = render(<LatencyWaterfall latencyMs={{}} />);
    expect(container).toBeEmptyDOMElement();
  });
});
