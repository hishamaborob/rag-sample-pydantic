import { useState } from "react";
import { ApiError, submitFeedback } from "../api";

interface FeedbackButtonsProps {
  query: string;
  answerId: string;
  userId: string;
}

type FeedbackState = "idle" | "submitting" | "submitted" | "error";

export function FeedbackButtons({ query, answerId, userId }: FeedbackButtonsProps) {
  const [state, setState] = useState<FeedbackState>("idle");
  const [error, setError] = useState<string | null>(null);

  async function send(helpful: boolean) {
    setState("submitting");
    setError(null);
    try {
      await submitFeedback({ query, answer_id: answerId, helpful, user_id: userId });
      setState("submitted");
    } catch (err) {
      setState("error");
      setError(err instanceof ApiError ? err.message : "Failed to submit feedback.");
    }
  }

  if (state === "submitted") {
    return <p className="feedback-done">Thanks for the feedback!</p>;
  }

  return (
    <div className="feedback-buttons" aria-label="Was this helpful?">
      <span>Was this helpful?</span>
      <button
        type="button"
        onClick={() => void send(true)}
        disabled={state === "submitting"}
      >
        Yes
      </button>
      <button
        type="button"
        onClick={() => void send(false)}
        disabled={state === "submitting"}
      >
        No
      </button>
      {state === "error" && <span role="alert" className="feedback-error">{error}</span>}
    </div>
  );
}
