"""Synthèse factuelle de données structurées SILLAGE.
Aucune citation documentaire ni recommandation inventée.
"""

def summarize(topic_id, gt, catalog):
    series = gt.get("series", [])
    counts = catalog.get("counts", {})
    observations = []

    for s in series:
        observations.append({
            "market": s["country_iso2"],
            "last_month": s["last_month"],
            "last_index": s["last_index"],
            "observations": s["observations"],
            "normalization_scope_id":
                s["normalization_scope_id"],
        })

    return {
        "topic_id": topic_id,
        "type": "STRUCTURED_DATA_SUMMARY",
        "google_trends": {
            "status": gt.get("status"),
            "markets": observations,
            "interpretation": (
                "Indices relatifs de recherche. "
                "Les niveaux entre périmètres de "
                "normalisation distincts ne sont "
                "pas directement comparables."
            ),
        },
        "product_candidates": {
            "off": counts.get("OFF", 0),
            "caa": counts.get("CAA", 0),
            "status": "NOT_REVIEWED_AS_MARKET_EVIDENCE",
        },
        "limitations": [
            "Les correspondances OFF sont candidates.",
            "Les déclarations CAA ne prouvent pas les ventes.",
            "Les recherches Google Trends ne sont pas des ventes.",
            "Aucune recommandation commerciale automatique.",
        ],
        "human_decision_required": True,
    }
