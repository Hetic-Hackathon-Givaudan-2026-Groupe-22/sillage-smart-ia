"""Recherche multilingue exploratoire sur OFF et CAA.
Aucune approbation documentaire n'est attribuée.
"""
import json
import unicodedata
from pathlib import Path
from collections import Counter

STAGING = Path(__file__).resolve().parent / "data/staging"

# Alias initiaux contrôlés : élargir depuis le catalogue
# GT150 après vérification des termes et du contexte.
ALIASES = {
    "matcha": ["matcha", "抹茶", "말차", "ماتشا"],
    "yuzu": ["yuzu", "柚子", "ゆず", "ユズ", "유자"],
    "baklava": ["baklava", "baklavas", "بقلاوة", "バクラヴァ", "바클라바"],
    "chocolate": ["chocolate", "chocolates", "chocolat", "chocolats", "チョコレート", "초콜릿", "شوكولاتة"],
    "acai_bowl": ["acai bowl", "açaí bowl", "acai bowls", "açaí bowls", "アサイーボウル", "아사이볼"],
    "pistachio": [
        "pistachio", "pistachios",
        "pistache", "pistaches",
        "ピスタチオ", "피스타치오", "فستق"
    ]
}

def normalize(text):
    return unicodedata.normalize(
        "NFKC", str(text or "")
    ).casefold()

def find_concept(concept, limit=10):
    terms = [normalize(x) for x in
             ALIASES.get(concept, [concept])]

    counts = Counter()
    matches = []

    for source, filename in [
        ("OFF", "off_candidates.jsonl"),
        ("CAA", "caa_candidates.jsonl")
    ]:
        path = STAGING / filename
        if not path.exists():
            raise FileNotFoundError(path)

        with path.open(encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue

                r = json.loads(line)
                title = normalize(r.get("title"))
                content = normalize(r.get("content"))

                matched_title = [
                    t for t in terms if t in title
                ]
                matched_content = [
                    t for t in terms if t in content
                ]

                if matched_title:
                    match_type = "TITLE"
                elif matched_content:
                    match_type = "CONTENT"
                else:
                    continue

                counts[f"{source}_{match_type}"] += 1

                # Quelques exemples par categorie.
                if sum(
                    x["source"] == source and
                    x["match_type"] == match_type
                    for x in matches
                ) < limit:
                    matches.append({
                        "source": source,
                        "match_type": match_type,
                        "title": r.get("title"),
                        "matched_aliases": (
                            matched_title or matched_content
                        ),
                        "source_url": r.get("source_url"),
                        "review_status": r.get("review_status"),
                        "rights_status": r.get("rights_status"),
                        "evidence_status":
                            "UNVERIFIED_CANDIDATE"
                    })

    return {
        "topic_id": concept,
        "aliases_used": ALIASES.get(concept, [concept]),
        "counts": dict(counts),
        "samples": matches,
        "status": "EXPLORATORY_NOT_RAG_EVIDENCE"
    }

if __name__ == "__main__":
    report = find_concept("pistachio", limit=3)
    Path("M5_MULTILINGUAL_RESULTAT.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )
    print("Rapport cree : M5_MULTILINGUAL_RESULTAT.json")
    print("Correspondances :", report["counts"])
