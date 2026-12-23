import { useState } from "react";
import { AnswerView } from "./components/AnswerView";
import { QueryForm } from "./components/QueryForm";
import { ApiError, submitQuery } from "./api";
import type { RAGAnswer, Role } from "./types";

type QueryState =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "success"; answer: RAGAnswer }
  | { status: "error"; message: string };

export function App() {
  const [state, setState] = useState<QueryState>({ status: "idle" });
  const [lastQuery, setLastQuery] = useState<{ query: string; userId: string } | null>(
    null,
  );

  async function handleSubmit(args: { query: string; role: Role; userId: string }) {
    setState({ status: "loading" });
    setLastQuery({ query: args.query, userId: args.userId });
    try {
      const answer = await submitQuery({
        query: args.query,
        role: args.role,
        user_id: args.userId,
      });
      setState({ status: "success", answer });
    } catch (err) {
      setState({
        status: "error",
        message: err instanceof ApiError ? err.message : "Request failed.",
      });
    }
  }

  return (
    <main className="app">
      <header>
        <h1>AcmeCorp RAG Console</h1>
        <p className="subtitle">
          Role-aware internal knowledge assistant — ask a question, inspect what
          it retrieved and how long each stage took, then say whether it helped.
        </p>
      </header>

      <QueryForm onSubmit={(args) => void handleSubmit(args)} disabled={state.status === "loading"} />

      {state.status === "loading" && <p className="status-line">Asking...</p>}
      {state.status === "error" && (
        <p className="status-line status-error" role="alert">
          {state.message}
        </p>
      )}
      {state.status === "success" && lastQuery && (
        <AnswerView answer={state.answer} query={lastQuery.query} userId={lastQuery.userId} />
      )}
    </main>
  );
}
