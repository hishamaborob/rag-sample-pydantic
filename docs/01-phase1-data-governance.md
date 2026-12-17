# 01 — Phase 1: Data & Governance

Stage 1 builds `services/ingestion_governance/` — the pipeline that turns `data/sample_docs/` into DynamoDB manifests and ACL-tagged Qdrant vectors. This doc covers the concepts it exists to teach: incremental change detection, duplicate/stale-version auditing, ACL mapping, and the trade-offs between three chunking strategies.

## 1. Why a separate ingestion stage at all

It's tempting to treat ingestion as "read file, embed, upsert" and move on. Three things make that naive version wrong for a real knowledge base:

1. **Re-running it shouldn't redo everything.** A 10,000-document corpus with one changed file should not re-embed 10,000 documents.
2. **The corpus will contain junk.** Duplicate drafts, superseded policies, and copy-pasted content are the norm in real internal wikis, not the exception.
3. **Access control has to be decided at write time, not read time.** If a chunk's ACL tag is wrong, every later retrieval for every role is wrong too — governance bugs here are the highest-leverage bugs in the whole system.

## 2. Hash-diff incremental ingestion

Every document gets a `content_hash = sha256(raw_file_bytes)` — the **whole** file including front matter, not just the body. That's deliberate: an ACL change (editing `acl_roles` in front matter) must trigger re-ingestion even if the prose didn't change, because the stored `ChunkRecord.acl_roles` would otherwise go stale.

`DuplicateAuditor.audit()` checks, in order:

1. **Unchanged** — the stored `DocumentRecord` for this `doc_id` already has this exact hash → `skip`. This is the whole incremental story: re-running `uv run ingest` over an untouched corpus is a true no-op, verified live in this stage (see §6).
2. **Byte-identical duplicate** — some *other* `doc_id` already has this exact hash → `status="duplicate"`. This is real content-addressed detection, not a front-matter claim — two files with identical bytes are flagged automatically regardless of what either one's metadata says.
3. **Otherwise** — trust the front matter's `status` / `superseded_by`. Detecting that `pto_policy_2024_draft.md` is a *stale, non-identical* draft of `pto_policy_2026_final.md` is a semantic-similarity problem (near-duplicate detection), not a hash problem — out of scope here. A production system would add embedding-similarity dedup on top of this hash-based layer for that case; this stage's auditor is explicit about which kind of duplication it can and can't catch.

## 3. ACL mapping

`resolve_acl_roles()` reads `acl_roles` from front matter first; if absent, it falls back to a folder-based default (`public/ → ["public"]`, `hr/ → ["employee", "hr"]`, etc.). The sample dataset's front matter is deliberately explicit everywhere, but the fallback exists so a new file dropped into `hr/` without metadata doesn't silently become unreadable *or* world-readable — it gets an auditable default instead of an error.

A deliberate modeling choice: `AccessContext.role` is a single value, not a set. A user queries *as* `employee`, `hr`, `finance`, `engineering`, or `public` — matching the role-selector UI described for `apps/web` in Stage 5. `acl_roles=["employee", "finance"]` on the expense policy means "visible to a generic employee query *and* to a finance query" — not "visible to a user who happens to hold both roles." Department-only runbooks (`procurement_runbook.md`, `deployment_policy.md`, `incident_response_runbook.md`) deliberately omit `"employee"` so they stay invisible to the generic role.

**One subtlety the integration tests caught live:** `"public"` has to mean "visible to every role," not "visible only to users whose role is literally `public`." The first version of `QdrantVectorStore.search` filtered on `acl_roles contains access.role` alone — which passed every unit test but failed the ACL-isolation integration test, because a `finance` query couldn't see `public`-tagged chunks. The fix was a filter of `acl_roles contains (access.role OR "public")`. This is exactly the kind of bug an integration test earns its keep catching — a unit test of the filter logic in isolation would have encoded the same wrong assumption.

## 4. Pre-retrieval ACL filtering, concretely

`QdrantVectorStore.search()` builds the role check into `query_filter` on `query_points()` — it's evaluated by Qdrant's HNSW search itself, not applied to results afterward. Concretely:

```python
acl_filter = Filter(must=[
    FieldCondition(key="acl_roles", match=MatchAny(any=[access.role, "public"]))
])
```

See `docs/00-architecture.md` §3 for why this matters beyond "it's faster": post-filtering can silently starve `top_k`, and it leaks a restricted chunk's existence through timing/ranking side effects even when its text never reaches the caller. Pre-filtering has neither problem.

## 5. Three chunking strategies, compared

All three implement the same `Chunker` Protocol (`chunk(document, text) -> list[ChunkRecord]`) and are selected via `--strategy` on the CLI — nothing downstream cares which one produced a given `ChunkRecord`.

| Strategy | Unit of split | Preserves structure? | Overlap? | Best for |
|---|---|---|---|---|
| `fixed` | N whitespace tokens | No — can split mid-table or mid-sentence | Yes, fixed stride | Simple baseline; uniform chunk size for cost estimation |
| `structure_aware` | Markdown heading sections | Yes — one chunk per leaf section, tagged with full heading path (e.g. `PTO Policy > Accrual Rates > Full-Time Employees`) | No | Policy/reference docs with real heading hierarchies and tables (this corpus) |
| `sentence_window` | N sentences | Partially — respects sentence boundaries, not headings | Yes, deliberately (`stride < window_size`) | Prose-heavy runbooks where the answer sentence needs surrounding context even near a chunk edge |

Run against the same document, the three strategies produce **different chunk counts** and **different boundaries** — verified directly in `test_chunkers.py::test_three_strategies_produce_different_chunk_counts_on_same_input`. Concretely, on `pto_policy_2026_final.md`, `structure_aware` keeps the "Full-Time Employees" accrual table intact in one chunk (verified in `test_structure_aware_chunker_keeps_tables_intact`), while `fixed` has no awareness of the table at all and will cut it wherever the token count lands.

## 6. The pipeline, end to end

```
load_documents(root)                         # loader.py: split front matter / body per file
  -> compute_content_hash(raw_bytes)         # hashing.py
  -> DuplicateAuditor.audit(...)             # auditor.py: skip | ingest(status, superseded_by)
  -> resolve_acl_roles(...)                  # acl_mapper.py
  -> chunker.chunk(document, body)           # chunkers/{fixed,structure_aware,sentence_window}.py
  -> embedding_provider.embed(chunk_texts)   # packages/providers (Ollama or offline/fastembed)
  -> chunk_repo.put_many(chunks)             # DynamoDB
  -> vector_store.upsert(chunks, vectors)    # Qdrant, payload includes acl_roles
  -> document_repo.put(document)             # DynamoDB
```

`IngestionPipeline` (`pipeline.py`) only depends on `contracts` Protocols — `DocumentRepository`, `ChunkRepository`, `VectorStore`, `EmbeddingProvider`, `Chunker`. `cli.py` is the one module that imports concrete adapters (`boto3`, `qdrant-client`, the embedding adapters from `packages/providers`) and wires them together. That split is what makes the pipeline testable without Docker: the auditor/ACL/chunker unit tests use in-memory fakes (`tests/conftest.py`) that satisfy the same Protocols the real DynamoDB/Qdrant adapters do.

### Why `packages/providers` exists (and why now, not Stage 2)

The original plan named "Ollama embedding-provider adapter" as Stage 2 work. Building it here instead — in a new shared `packages/providers/` rather than inside `services/ingestion_governance/` — was a deliberate deviation, for one reason: ingestion has to write real vectors to Qdrant *in this stage*, so some `EmbeddingProvider` has to exist now regardless. Putting the concrete adapters (both `OllamaEmbeddingProvider` and the offline `FastEmbedEmbeddingProvider`, plus the DynamoDB/Qdrant storage adapters) in a shared package means Stage 2's `mcp_retrieval_server` reuses them instead of duplicating them or importing across service boundaries. `packages/contracts` still holds only the Protocols and data models; `packages/providers` holds everything that implements them.

### Offline-first by default

`FastEmbedEmbeddingProvider` (local ONNX model, `BAAI/bge-small-en-v1.5`, 384-dim, no torch, no daemon) is what every test in this stage uses, including the live ACL-isolation integration test. `OllamaEmbeddingProvider` exists and is wired into the CLI (`--embedding-provider ollama`, the default) for the real local-dev path once a daemon is running — but nothing in the test suite requires it, per the project's offline-fallback requirement.

## 7. Running it yourself

```bash
# Real demo path (requires a running Ollama daemon with embeddinggemma pulled):
uv run ingest --source data/sample_docs --strategy structure_aware

# No-daemon path (what the test suite uses):
uv run ingest --source data/sample_docs --strategy structure_aware --embedding-provider offline

# Re-run immediately after — every document should report [skip] ... unchanged:
uv run ingest --source data/sample_docs --strategy structure_aware --embedding-provider offline
```
