"""Recherche exploratoire sur les sources réelles OFF et CAA.

Les résultats sont des candidats non validés.
Ils ne constituent pas des citations RAG approuvées.
"""
import json
from pathlib import Path

STAGING = Path(__file__).resolve().parent / "data/staging"


def search_candidates(query, limit=10):
    query = query.strip().casefold()

    if len(query) < 2:
        raise ValueError("Requête trop courte")

    limit = max(1, min(int(limit), 50))
    results = []
    counts = {"OFF": 0, "CAA": 0}

    sources = {
        "OFF": STAGING / "off_candidates.jsonl",
        "CAA": STAGING / "caa_candidates.jsonl",
    }

    for source, path in sources.items():
        if not path.is_file():
            raise FileNotFoundError(path)

        with path.open(encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue

                record = json.loads(line)

                searchable = " ".join([
                    str(record.get("title") or ""),
                    str(record.get("content") or ""),
                    " ".join(record.get("topic_ids") or []),
                ]).casefold()

                if query not in searchable:
                    continue

                counts[source] += 1

                if len(results) < limit:
                    results.append({
                        "source": source,
                        "doc_id": record.get("doc_id"),
                        "title": record.get("title"),
                        "source_url": record.get("source_url"),
                        "review_status": record.get("review_status"),
                        "rights_status": record.get("rights_status"),
                        "evidence_status": "UNVERIFIED_CANDIDATE",
                    })

    return {
        "query": query,
        "source_counts": counts,
        "results": results,
        "status": "EXPLORATORY_NOT_RAG_EVIDENCE",
    }


if __name__ == "__main__":
    import sys

    query = sys.argv[1] if len(sys.argv) > 1 else "pistachio"

    print(json.dumps(
        search_candidates(query),
        ensure_ascii=False,
        indent=2
    ))
