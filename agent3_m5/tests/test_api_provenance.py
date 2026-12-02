from agent3_m5.api_provenance import (
    sanitize_evidence,
    provenance_report
)


def internal(chunk_id):
    return {
        "chunk_id": chunk_id,
        "doc_id": "sillage_internal_pistachio_20261202",
        "title": "Note technique interne",
        "source_type": "internal_analysis",
        "published_at": "2026-12-02",
        "available_at": "2026-12-02",
        "rights_status": "internal_use_approved",
        "source_url":
            "https://trends.google.com/trends/explore",
    }


def test_internal_note_has_no_false_document_link():
    result = sanitize_evidence([internal("a")])[0]

    assert result["source_url"] is None
    assert result["document_url"] is None
    assert result["underlying_data_url"].startswith(
        "https://trends.google.com"
    )


def test_two_passages_still_one_document():
    result = sanitize_evidence([
        internal("a"), internal("b")
    ])
    report = provenance_report(result)

    assert report["n_cited_passages"] == 2
    assert report["n_unique_documents"] == 1
    assert report["n_internal_derived_documents"] == 1


def test_no_independent_validation_invented():
    result = sanitize_evidence([internal("a")])
    report = provenance_report(result)

    assert report["n_independently_validated_documents"] == 0
    assert report["independent_validation_status"] == (
        "NOT_ESTABLISHED"
    )


def test_unverified_external_url_not_marked_verified():
    external = {
        **internal("c"),
        "doc_id": "external_1",
        "source_type": "external_article",
        "source_url": "https://example.org/article"
    }

    result = sanitize_evidence([external])[0]

    assert result["document_origin"] == (
        "EXTERNAL_OR_OTHER_UNVERIFIED"
    )
    assert result["document_url_verified"] is False
    assert result["independent_validation"] is False
