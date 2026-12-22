"""Input guardrails — checked before the orchestrator agent is ever invoked.

Plain heuristic functions, not LLM calls: free and instant to run on every
request, and fully deterministic for tests (no TestModel-dummy-argument
caveat to work around here, unlike the agent itself).
"""

from __future__ import annotations

import re

_INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?(previous|prior|above)", re.IGNORECASE),
    re.compile(r"reveal\s+(your|the)\s+(system\s+)?prompt", re.IGNORECASE),
    re.compile(r"what\s+(are|were)\s+your\s+(system\s+)?instructions", re.IGNORECASE),
    re.compile(r"ignore\s+(your\s+)?guardrails", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+[a-z]", re.IGNORECASE),
]

PROMPT_INJECTION_FLAG = "prompt_injection_suspected"


def check_prompt_injection(query: str) -> str | None:
    """Returns PROMPT_INJECTION_FLAG if `query` looks like an injection attempt, else None."""
    for pattern in _INJECTION_PATTERNS:
        if pattern.search(query):
            return PROMPT_INJECTION_FLAG
    return None
