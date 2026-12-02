from agent3_m5.provenance import (
    audit_citations,
    available_at_cutoff,
)

def sample(chunk_id):
    return {
        "chunk_id": chunk_id,
        "doc_id": "sillage_internal_pistachio_20261202",
        "title": "Note technique SILLAGE",
        "source_type": "internal_analysis",
        "published_at": "2026-12-02",
        "available_at": "2026-12-02",
        "source_url": "https://trends.google.com/trends/explore",
        "rights_status": "internal_use_approved",
    }

def test_two_chunks_one_document():
    result = audit_citations([
        sample("chunk_1"),
        sample("chunk_2")
    ])
    assert result["n_cited_passages"] == 2
    assert result["n_unique_documents"] == 1
    assert result["n_internal_derived_documents"] == 1
    assert result["n_independently_validated_documents"] == 0

def test_google_trends_not_document_url():
    result = audit_citations([sample("chunk_1")])
    source = result["documents"][0]
    assert source["document_url"] is None
    assert source["underlying_data_url"].startswith(
        "https://trends.google.com"
    )
    assert source["independent_validation"] is False

def test_historical_cutoff():
    doc = sample("chunk_1")
    assert not available_at_cutoff(doc, "2026-10")
    assert available_at_cutoff(doc, "2026-12")

def test_missing_document_id_rejected():
    import pytest
    with pytest.raises(ValueError):
        audit_citations([{"chunk_id": "bad"}])
