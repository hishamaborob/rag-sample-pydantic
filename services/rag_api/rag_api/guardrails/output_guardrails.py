"""Output guardrails — checked after the agent produces retrieved chunks,
before they're turned into citations and returned to the caller.
"""

from __future__ import annotations

from contracts import AccessContext, RetrievedChunk

ACL_VIOLATION_FLAG = "citation_acl_violation_stripped"


def filter_acl_violations(
    access: AccessContext, chunks: list[RetrievedChunk]
) -> tuple[list[RetrievedChunk], str | None]:
    """Defense-in-depth: re-checks each retrieved chunk's ACL against the
    caller's role, even though Qdrant's pre-retrieval filter should already
    have excluded anything the caller can't see. Strips any chunk that
    fails this check (rather than erroring out the whole request) and
    returns ACL_VIOLATION_FLAG if anything was actually stripped.

    This should never trigger under correct operation — it exists as the
    last line of defense if retrieval-side ACL enforcement ever regresses
    (a new VectorStore implementation, a caching layer, etc.).
    """
    allowed = []
    violation_found = False
    for retrieved in chunks:
        roles = retrieved.chunk.acl_roles
        if access.role in roles or "public" in roles:
            allowed.append(retrieved)
        else:
            violation_found = True
    flag = ACL_VIOLATION_FLAG if violation_found else None
    return allowed, flag
