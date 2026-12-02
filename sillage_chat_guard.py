"""Contrôles factuels ciblés pour le chat SILLAGE.

Ces contrôles ne prouvent pas que chaque phrase de Qwen est vraie.
Ils détectent des erreurs connues et produisent un repli
déterministe fondé sur les sorties des agents.
"""
import re

COUNTRY_NAMES = {
    "FR": "France",
    "JP": "Japon",
    "US": "États-Unis",
    "KR": "Corée du Sud",
    "AE": "Émirats arabes unis",
    "SA": "Arabie saoudite",
}

COUNTRY_PATTERNS = {
    "SA": r"\barabie\s+saoudite\b",
    "AE": r"\b(?:émirats|emirats)\s+arabes\s+unis\b",
    "JP": r"\bjapon\b",
    "FR": r"\bfrance\b",
    "US": r"\b(?:états|etats)[-\s]+unis\b",
    "KR": r"\bcorée\s+du\s+sud\b",
}


def factual_fallback(question, context):
    a1 = context.get("agent1") or {}
    a2 = context.get("agent2") or {}

    leader = a2.get("lead_candidate") or {}
    market = leader.get("market")
    lead_name = COUNTRY_NAMES.get(market, market or "inconnu")
    lead_month = leader.get("first_signal_month") or "inconnu"

    first_signals = a2.get("first_signals") or []
    chronology = []

    for event in first_signals:
        code = event.get("market")
        month = event.get("first_signal_month")
        if code and month:
            chronology.append(
                f"{COUNTRY_NAMES.get(code, code)} ({code}) : {month}"
            )

    parts = [
        f"Selon la méthode M4, le marché précurseur candidat "
        f"est {lead_name} ({market}), avec un premier signal "
        f"détecté en {lead_month}."
    ]

    if chronology:
        parts.append(
            "Chronologie des premiers signaux confirmés : "
            + " ; ".join(chronology) + "."
        )

    if re.search(r"prouv|caus|influenc|diffus", question, re.I):
        parts.append(
            "Cette chronologie ne démontre pas de causalité "
            "entre les marchés. Les corrélations éventuelles "
            "sont seulement indicatives."
        )

    if re.search(r"prévis|predi|m\+|avenir|six mois", question, re.I):
        forecasts = a1.get("forecasts") or {}
        for horizon in ("M_plus_1", "M_plus_3", "M_plus_6"):
            value = forecasts.get(horizon) or {}
            if "index" in value and "month" in value:
                parts.append(
                    f"Prévision {horizon} : indice "
                    f"{value['index']} en {value['month']}."
                )

    parts.append(
        "Les indices Google Trends mesurent un intérêt relatif "
        "de recherche, pas les ventes. Les résultats restent "
        "soumis à une validation humaine."
    )
    return " ".join(parts)


def validate_chat_answer(answer, question, context):
    a2 = context.get("agent2") or {}
    markets = set()

    for item in a2.get("first_signals") or []:
        code = item.get("market")
        if code:
            markets.add(code)

    lead = (a2.get("lead_candidate") or {}).get("market")
    if lead:
        markets.add(lead)

    issues = []

    # Vérifie les pays nommés dans la réponse du modèle.
    # Une mention hors marchés étudiés peut être légitime dans
    # d'autres situations : ce filtre est conservateur.
    for code, pattern in COUNTRY_PATTERNS.items():
        if re.search(pattern, answer, re.IGNORECASE) and code not in markets:
            issues.append(f"COUNTRY_NOT_IN_M4:{code}")

    # Expressions qui affirment une causalité non démontrée.
    if re.search(
        r"\b(?:prouve|démontre|confirme)\s+que.{0,100}"
        r"\b(?:a causé|cause|a provoqué)\b",
        answer,
        re.IGNORECASE | re.DOTALL
    ):
        issues.append("UNSUPPORTED_CAUSAL_CLAIM")

    if issues:
        return {
            "answer": factual_fallback(question, context),
            "validation_status": "DETERMINISTIC_FALLBACK",
            "issues_detected": issues,
            "note": (
                "Une affirmation du modèle a été rejetée ; "
                "réponse reconstruite à partir des résultats M1-M4."
            ),
        }

    return {
        "answer": answer,
        "validation_status": "TARGETED_CHECKS_PASSED",
        "issues_detected": [],
        "note": (
            "Contrôles ciblés réussis. La véracité de chaque "
            "affirmation n'est pas garantie automatiquement."
        ),
    }
