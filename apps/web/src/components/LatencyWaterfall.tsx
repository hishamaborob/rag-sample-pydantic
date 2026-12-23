// Renders RAGAnswer.latency_ms as a simple horizontal-bar waterfall.
// total_ms isn't itself a stage, just the sum used to scale the others.

const STAGE_LABELS: Record<string, string> = {
  input_guardrail_ms: "Input guardrail",
  retrieval_ms: "Retrieval",
  generation_ms: "Generation",
  agent_run_ms: "Agent run (retrieval + generation)",
  output_guardrail_ms: "Output guardrail",
  citation_build_ms: "Citation build",
};

const STAGE_ORDER = [
  "input_guardrail_ms",
  "retrieval_ms",
  "generation_ms",
  "agent_run_ms",
  "output_guardrail_ms",
  "citation_build_ms",
];

export function LatencyWaterfall({
  latencyMs,
}: {
  latencyMs: Record<string, number>;
}) {
  const totalMs = latencyMs.total_ms ?? 0;
  const stages = STAGE_ORDER.filter((key) => key in latencyMs);

  if (stages.length === 0) {
    return null;
  }

  return (
    <section className="latency-waterfall" aria-label="Latency breakdown">
      <h3>Latency breakdown</h3>
      <ul>
        {stages.map((key) => {
          const value = latencyMs[key];
          const widthPct = totalMs > 0 ? Math.min(100, (value / totalMs) * 100) : 0;
          return (
            <li key={key} className="latency-row">
              <span className="latency-label">{STAGE_LABELS[key] ?? key}</span>
              <div className="latency-bar-track">
                <div
                  className="latency-bar-fill"
                  style={{ width: `${widthPct}%` }}
                />
              </div>
              <span className="latency-value">{value.toFixed(1)} ms</span>
            </li>
          );
        })}
      </ul>
      <p className="latency-total">Total: {totalMs.toFixed(1)} ms</p>
    </section>
  );
}
