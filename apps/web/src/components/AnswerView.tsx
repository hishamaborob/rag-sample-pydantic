import type { RAGAnswer } from "../types";
import { ChunkInspector } from "./ChunkInspector";
import { FeedbackButtons } from "./FeedbackButtons";
import { LatencyWaterfall } from "./LatencyWaterfall";

export function AnswerView({
  answer,
  query,
  userId,
}: {
  answer: RAGAnswer;
  query: string;
  userId: string;
}) {
  return (
    <section className="answer-view" aria-label="Answer">
      {answer.guardrail_flags.length > 0 && (
        <p className="guardrail-banner" role="status">
          Flagged: {answer.guardrail_flags.join(", ")}
        </p>
      )}
      <p className="answer-text">{answer.answer}</p>
      {answer.citations.length > 0 && (
        <p className="answer-citation-refs">
          Sources:{" "}
          {answer.citations.map((_, index) => (
            <span key={index} className="citation-ref">
              [{index + 1}]
            </span>
          ))}
        </p>
      )}
      <FeedbackButtons query={query} answerId={answer.answer_id} userId={userId} />
      <ChunkInspector citations={answer.citations} />
      <LatencyWaterfall latencyMs={answer.latency_ms} />
    </section>
  );
}
