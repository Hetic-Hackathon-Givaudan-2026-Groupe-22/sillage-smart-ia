"""Revue exploratoire OFF / CAA, sans indexation RAG."""
import json
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parent / "data/staging"

def inspect(path, terms, source):
    counts = Counter()
    samples = {"TITLE": [], "CONTENT": []}

    with path.open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)

            title = str(r.get("title") or "").casefold()
            content = str(r.get("content") or "").casefold()

            if any(t.casefold() in title for t in terms):
                category = "TITLE"
            elif any(t.casefold() in content for t in terms):
                category = "CONTENT"
            else:
                continue

            counts[category] += 1

            if len(samples[category]) < 5:
                samples[category].append({
                    "title": r.get("title"),
                    "source_url": r.get("source_url"),
                    "review_status": r.get("review_status"),
                    "rights_status": r.get("rights_status"),
                    "evidence_status": "UNVERIFIED_CANDIDATE"
                })

    return {
        "source": source,
        "query_terms": terms,
        "counts": dict(counts),
        "examples": samples
    }

report = {
    "topic": "pistachio",
    "status": "EXPLORATORY_NOT_APPROVED_RAG",
    "OFF": inspect(
        ROOT / "off_candidates.jsonl",
        ["pistachio", "pistachios"],
        "OFF"
    ),
    "CAA": inspect(
        ROOT / "caa_candidates.jsonl",
        ["ピスタチオ", "pistachio"],
        "CAA_JAPAN"
    )
}

output = Path("M5_OFF_CAA_PISTACHIO_REVIEW.json")
output.write_text(
    json.dumps(report, ensure_ascii=False, indent=2),
    encoding="utf-8"
)
print(json.dumps(report, ensure_ascii=False, indent=2))
