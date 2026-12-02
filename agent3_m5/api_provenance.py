"""Présentation sécurisée des preuves RAG dans les APIs SILLAGE."""

from .provenance import document_provenance, audit_citations


def sanitize_evidence(references):
    safe = []

    for item in references:
        passage = dict(item)
        provenance = document_provenance(passage)

        derived = (
            provenance["document_origin"] == "INTERNAL_DERIVED"
        )

        if derived:
            # L'ancienne source_url désigne Google Trends,
            # PAS le document interne cité.
            passage["underlying_data_url"] = (
                passage.get("underlying_data_url")
                or passage.get("source_url")
            )
            passage["source_url"] = None
            passage["document_url"] = None
        else:
            # Les URLs des autres sources ne sont pas
            # automatiquement considérées comme vérifiées.
            passage["document_url"] = provenance["document_url"]
            passage["underlying_data_url"] = (
                provenance["underlying_data_url"]
            )

        passage["document_origin"] = provenance["document_origin"]
        passage["independent_validation"] = False
        passage["document_url_verified"] = (
            provenance["source_verification"]
            == "DIRECT_DOCUMENT_URL_VERIFIED"
        )
        passage["source_verification"] = (
            provenance["source_verification"]
        )
        safe.append(passage)

    return safe


def provenance_report(references):
    return audit_citations(references)
