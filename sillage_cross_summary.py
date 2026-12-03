"""Synthèse déterministe inter-agents SILLAGE IA.

Ne transforme pas les prévisions, associations candidates ou
signaux de recherche en preuves commerciales.
"""

def cross_agent_summary(a1: dict, a2: dict, a3: dict) -> dict:
    topic = a1.get("topic_id")

    if not all(
        a.get("topic_id") == topic for a in (a1, a2, a3)
    ):
        raise ValueError("Concepts incohérents entre agents")

    if len({
        a.get("as_of_month") for a in (a1, a2, a3)
    }) != 1:
        raise ValueError("Dates incohérentes entre agents")

    decision = a1.get("decision_final")
    m2 = a1.get("m2_context") or {}
    m3 = a1.get("m3_forecasts") or {}
    leader = a2.get("lead_market_candidate") or {}
    catalog = a3.get("catalog_context") or {}
    counts = catalog.get("counts") or {}

    warnings = [
        "Google Trends mesure un intérêt de recherche, pas les ventes.",
        "Les correspondances OFF/CAA restent exploratoires.",
        "Le marché précurseur M4 n'établit aucune causalité.",
        "Les prévisions M3 ne sont pas garanties.",
    ]

    review_required = (
        "NON_VALIDEE" in str(decision or "")
        or "REVUE" in str(decision or "")
        or "NON_VALIDEE" in str(m2.get("operational_gate", ""))
    )

    if review_required:
        warnings.append(
            "Agent 1 : revue M2 nécessaire ; "
            "ne pas produire de recommandation positive automatique."
        )

    if not leader.get("stable_across_thresholds", False):
        warnings.append(
            "Agent 2 : marché précurseur instable "
            "selon les seuils étudiés."
        )

    rag_status = a3.get("status")
    if rag_status == "NO_VERIFIABLE_DOCUMENT":
        warnings.append(
            "Aucun document RAG vérifiable disponible."
        )

    return {
        "type": "CROSS_AGENT_STRUCTURED_SUMMARY",
        "topic_id": topic,
        "as_of_month": a1.get("as_of_month"),
        "agent1": {
            "decision": decision,
            "classification": m2.get("classification_global"),
            "forecast_m_plus_1": m3.get("M_plus_1"),
            "forecast_m_plus_3": m3.get("M_plus_3"),
            "forecast_m_plus_6": m3.get("M_plus_6"),
            "execution_mode": a1.get("execution_mode"),
            "business_certified": a1.get(
                "business_certified", False
            ),
        },
        "agent2": {
            "lead_market_candidate": leader.get("market"),
            "first_signal_month": leader.get(
                "first_signal_month"
            ),
            "stable_across_thresholds": leader.get(
                "stable_across_thresholds"
            ),
            "markets_analyzed": a2.get(
                "markets_analyzed", []
            ),
            "causality_claimed": False,
        },
        "agent3": {
            "trends_status": (
                a3.get("google_trends_context") or {}
            ).get("status"),
            "off_candidates": counts.get("OFF", 0),
            "caa_candidates": counts.get("CAA", 0),
            "documentary_rag_status": rag_status,
            "candidate_evidence_status":
                "EXPLORATORY_NOT_RAG_EVIDENCE",
        },
        "requires_m2_review": review_required,
        "warnings": warnings,
        "human_decision_required": True,
        "commercial_recommendation": None,
    }
