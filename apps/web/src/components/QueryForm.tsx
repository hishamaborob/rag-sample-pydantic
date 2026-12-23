import { useState } from "react";
import type { Role } from "../types";
import { ROLES } from "../types";

interface QueryFormProps {
  onSubmit: (args: { query: string; role: Role; userId: string }) => void;
  disabled: boolean;
}

export function QueryForm({ onSubmit, disabled }: QueryFormProps) {
  const [query, setQuery] = useState("");
  const [role, setRole] = useState<Role>("employee");
  const [userId, setUserId] = useState("demo-user");

  function handleSubmit(event: React.FormEvent) {
    event.preventDefault();
    if (!query.trim()) {
      return;
    }
    onSubmit({ query: query.trim(), role, userId: userId.trim() || "demo-user" });
  }

  return (
    <form onSubmit={handleSubmit} className="query-form">
      <div className="query-form-row">
        <label htmlFor="role-select">Role</label>
        <select
          id="role-select"
          value={role}
          onChange={(event) => setRole(event.target.value as Role)}
        >
          {ROLES.map((r) => (
            <option key={r} value={r}>
              {r}
            </option>
          ))}
        </select>

        <label htmlFor="user-id-input">User ID</label>
        <input
          id="user-id-input"
          type="text"
          value={userId}
          onChange={(event) => setUserId(event.target.value)}
        />
      </div>

      <div className="query-form-row">
        <label htmlFor="query-input" className="sr-only">
          Question
        </label>
        <input
          id="query-input"
          type="text"
          placeholder="Ask AcmeCorp's knowledge base..."
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          className="query-input"
        />
        <button type="submit" disabled={disabled}>
          {disabled ? "Asking..." : "Ask"}
        </button>
      </div>
    </form>
  );
}
