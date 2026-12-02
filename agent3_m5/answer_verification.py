"""Contrôle conservateur des dates explicites dans une réponse RAG."""
import re
import unicodedata

MONTHS = {
    "janvier": 1, "fevrier": 2, "mars": 3,
    "avril": 4, "mai": 5, "juin": 6,
    "juillet": 7, "aout": 8, "septembre": 9,
    "octobre": 10, "novembre": 11, "decembre": 12,
}

def normalize(text):
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(
        c for c in text if not unicodedata.combining(c)
    )

def explicit_months(text):
    text = normalize(text)
    found = set()

    for y, m in re.findall(
        r"\b(20\d{2})-(0[1-9]|1[0-2])(?:-\d{2})?\b",
        text
    ):
        found.add(f"{y}-{m}")

    pattern = (
        r"\b(" + "|".join(MONTHS) +
        r")\s+(20\d{2})\b"
    )

    for month, year in re.findall(pattern, text):
        found.add(f"{year}-{MONTHS[month]:02d}")

    return found

def verify_answer_dates(answer, citations):
    if not isinstance(answer, str) or not answer.strip():
        return {
            "valid": False,
            "reason": "EMPTY_ANSWER",
            "unsupported_dates": []
        }

    source_text = " ".join(
        str(c.get("excerpt") or "") + " " +
        str(c.get("published_at") or "") + " " +
        str(c.get("available_at") or "")
        for c in citations
    )

    supported = explicit_months(source_text)
    mentioned = explicit_months(answer)
    unsupported = sorted(mentioned - supported)

    return {
        "valid": not unsupported,
        "reason": (
            "DATES_GROUNDED_IN_CITED_PASSAGES"
            if not unsupported
            else "UNSUPPORTED_DATES_IN_ANSWER"
        ),
        "unsupported_dates": unsupported,
        "checked_dates": sorted(mentioned),
        "limitations": (
            "Contrôle des mois explicites uniquement ; "
            "ne certifie pas tous les chiffres ni les affirmations."
        )
    }
