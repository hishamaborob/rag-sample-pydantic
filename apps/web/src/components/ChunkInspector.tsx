import type { Citation } from "../types";

// RAGAnswer only carries the chunks that made it into the final answer
// (Citation[]), not every candidate retrieved before reranking — so "the
// retrieved chunks" the UI can inspect are exactly these.
export function ChunkInspector({ citations }: { citations: Citation[] }) {
  if (citations.length === 0) {
    return <p className="chunk-inspector-empty">No chunks were cited for this answer.</p>;
  }

  return (
    <section className="chunk-inspector" aria-label="Retrieved chunks">
      <h3>Retrieved chunks ({citations.length})</h3>
      <ol>
        {citations.map((citation, index) => (
          <li key={citation.chunk_id} className="chunk-card">
            <div className="chunk-card-header">
              <span className="chunk-index">[{index + 1}]</span>
              <span className="chunk-source">{citation.source_path}</span>
            </div>
            <p className="chunk-snippet">{citation.snippet}</p>
            <p className="chunk-ids">
              doc: {citation.doc_id} · chunk: {citation.chunk_id}
            </p>
          </li>
        ))}
      </ol>
    </section>
  );
}
