import { defineConfig, devices } from "@playwright/test";

// Not run by default (no pretest hook, not part of `npm test`) — this
// needs the full live stack: infra/docker-compose.yml up, the sample docs
// ingested, `uv run rag-api` running, and this app's dev server running.
// Mirrors the backend's pytest `integration` marker: same idea, same
// reason it's opt-in (see CLAUDE.md's testing conventions).
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  retries: 0,
  reporter: "line",
  // Real generation against a CPU-only qwen3:8b has been observed taking
  // up to ~90s cold (docs/03-...md §16.1) — well past Playwright's 30s
  // default test timeout, so this raises it rather than the test being
  // flaky against real hardware.
  timeout: 240_000,
  use: {
    baseURL: process.env.WEB_BASE_URL ?? "http://localhost:5173",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
