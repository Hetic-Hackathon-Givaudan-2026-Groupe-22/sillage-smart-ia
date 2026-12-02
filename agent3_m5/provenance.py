"""Contrôle de provenance documentaire SILLAGE M5.

Une citation est un passage, pas une source indépendante.
Une note issue des résultats ML ne valide pas ces résultats.
Ne jamais présenter une URL sous-jacente comme URL du document.
"""
from __future__ import annotations

from collections import Counter
from datetime import date
from urllib.parse import urlparse


def is_direct_document_url(url):
    if not isinstance(url, str) or not url:
        return False
    parsed = urlparse(url)
    return (
        parsed.scheme == "https"
        and bool(parsed.hostname)
        and not parsed.username
        and not parsed.password
    )


def document_provenance(chunk):
    doc_id = str(chunk.get("doc_id") or "")
    source_type = str(chunk.get("source_type") or "")

    derived = (
        source_type == "internal_analysis"
        or doc_id.startswith("sillage_internal_")
    )

    # L'URL d'un document doit être explicitement vérifiée.
    verified_direct = (
        chunk.get("document_url_verified") is True
        and is_direct_document_url(chunk.get("document_url"))
    )

    document_url = (
        chunk["document_url"] if verified_direct else None
    )

    return {
        "doc_id": doc_id,
        "title": chunk.get("title"),
        "document_origin": (
            "INTERNAL_DERIVED" if derived
            else "EXTERNAL_OR_OTHER_UNVERIFIED"
        ),
        "document_url": document_url,
        "underlying_data_url": (
            chunk.get("source_url") if derived else None
        ),
        "published_at": chunk.get("published_at"),
        "available_at": chunk.get("available_at"),
        "independent_validation": False,
        "source_verification": (
            "DIRECT_DOCUMENT_URL_VERIFIED"
            if verified_direct else
            "DOCUMENT_URL_NOT_VERIFIED"
        ),
        "rights_status": chunk.get("rights_status"),
    }


def audit_citations(chunks):
    documents = {}

    for chunk in chunks:
        doc_id = str(chunk.get("doc_id") or "")
        if not doc_id:
            raise ValueError("Citation sans doc_id")

        provenance = document_provenance(chunk)
        if doc_id in documents:
            existing = documents[doc_id]
            for field in ("document_origin", "published_at",
                          "available_at", "rights_status"):
                if provenance[field] != existing[field]:
                    raise ValueError(
                        f"Métadonnées incohérentes : {doc_id}"
                    )
        else:
            documents[doc_id] = provenance

    types = Counter(
        doc["document_origin"]
        for doc in documents.values()
    )

    return {
        "n_cited_passages": len(chunks),
        "n_unique_documents": len(documents),
        "n_internal_derived_documents": types.get(
            "INTERNAL_DERIVED", 0
        ),
        "n_independently_validated_documents": 0,
        "independent_validation_status":
            "NOT_ESTABLISHED",
        "documents": list(documents.values()),
        "warning": (
            "Le nombre de passages ne mesure pas "
            "le nombre de sources indépendantes. "
            "Aucune validation externe indépendante "
            "n'est attestée automatiquement."
        ),
    }


def available_at_cutoff(chunk, as_of_month):
    """Filtre de sécurité historique pour un passage."""
    year, month = map(int, as_of_month.split("-"))
    if not 1 <= month <= 12:
        raise ValueError("Mois invalide")

    def earlier_or_same(iso_date):
        if not iso_date:
            return False
        return date.fromisoformat(str(iso_date)[:10]) < (
            date(year + (month == 12),
                 1 if month == 12 else month + 1,
                 1)
        )

    return (
        earlier_or_same(chunk.get("published_at"))
        and earlier_or_same(chunk.get("available_at"))
    )
