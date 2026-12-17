from pathlib import Path

from ingestion_governance.loader import load_document

SAMPLE_DOCS = Path(__file__).resolve().parents[3] / "data" / "sample_docs"


def test_load_document_splits_front_matter_and_body() -> None:
    path = SAMPLE_DOCS / "finance" / "expense_policy.md"
    raw = load_document(path, SAMPLE_DOCS)

    assert raw.relative_path == "finance/expense_policy.md"
    assert raw.front_matter["policy_code"] == "POL-FIN-409"
    assert raw.front_matter["acl_roles"] == ["employee", "finance"]
    assert "---" not in raw.body.splitlines()[0:1]
    assert "POL-FIN-409" in raw.body


def test_load_documents_covers_all_sample_roles() -> None:
    from ingestion_governance.loader import load_documents

    docs = load_documents(SAMPLE_DOCS)
    folders = {doc.relative_path.split("/")[0] for doc in docs}
    assert folders == {"public", "hr", "finance", "engineering"}
    assert len(docs) == 11
