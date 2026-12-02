"""Validation des citations et des dates du chat SILLAGE."""
from agent3_m5.answer_verification import verify_answer_dates


def validate_chat_evidence(answer, citation_ids, documentary, analysis):
    passages = documentary.get("retrieved_evidence") or []
    by_id = {p["chunk_id"]: p for p in passages}

    if not isinstance(citation_ids, list):
        return {
            "valid": False,
            "reason": "INVALID_CITATION_FORMAT",
            "citations": []
        }

    if any(
        not isinstance(cid, str) or cid not in by_id
        for cid in citation_ids
    ):
        return {
            "valid": False,
            "reason": "UNKNOWN_CITATION_ID",
            "citations": []
        }

    unique_ids = list(dict.fromkeys(citation_ids))
    cited = [by_id[cid] for cid in unique_ids]

    # Les résultats des agents constituent également un
    # contexte de dates calculées, distinct des citations.
    a1 = analysis["agent1"]
    a2 = analysis["agent2"]
    dates = [
        analysis["as_of_month"]
    ]

    for item in (a1.get("m3_forecasts") or {}).values():
        if isinstance(item, dict) and item.get("month"):
            dates.append(item["month"])

    for item in a2.get("first_signals") or []:
        if item.get("first_signal_month"):
            dates.append(item["first_signal_month"])

    for item in a2.get("lags") or []:
        if item.get("month"):
            dates.append(item["month"])

    gt = (analysis["agent3"].get("google_trends_context") or {})
    for series in gt.get("series") or []:
        for item in series.get("last_6_months") or []:
            if item.get("month"):
                dates.append(item["month"])

    date_sources = [
        {
            "excerpt": " ".join(dates),
            "published_at": "",
            "available_at": ""
        },
        *passages
    ]

    date_check = verify_answer_dates(answer, date_sources)

    if not date_check["valid"]:
        return {
            "valid": False,
            "reason": "UNSUPPORTED_DATES",
            "date_check": date_check,
            "citations": []
        }

    return {
        "valid": True,
        "reason": (
            "DOCUMENT_CITATIONS_VALIDATED"
            if cited else "AGENT_CONTEXT_ONLY_NO_DOCUMENT_CITATION"
        ),
        "citations": cited,
        "date_check": date_check,
        "n_unique_cited_documents": len({
            p["doc_id"] for p in cited
        }),
        "independent_validation_established": False
    }
