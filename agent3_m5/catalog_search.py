"""Consultation SQLite du catalogue réel OFF/CAA."""
import json
import sqlite3
from pathlib import Path
from .multilingual_search import ALIASES, normalize

DB = Path(__file__).resolve().parent / "data/catalog.sqlite3"

def search_catalog(topic_id: str, limit: int = 10):
    if not 2 <= len(topic_id) <= 100:
        raise ValueError("topic_id invalide")
    if not 1 <= limit <= 20:
        raise ValueError("limit invalide")
    if not DB.is_file():
        raise FileNotFoundError(DB)

    aliases = [normalize(a) for a in ALIASES.get(
        topic_id, [topic_id.replace("_", " ")]
    )]
    counts = {"OFF": 0, "CAA": 0}
    samples = []

    with sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True) as db:
        cursor = db.execute(
            "SELECT source,doc_id,title,content,source_url,"
            "rights_status,review_status,topic_ids "
            "FROM candidates"
        )

        title_matches = []
        content_matches = []

        for source, doc_id, title, content, url, rights, review, topics_json in cursor:
            title_normalized = normalize(title)
            content_normalized = normalize(content)

            try:
                topics = json.loads(topics_json or "[]")
            except json.JSONDecodeError:
                topics = []

            if topic_id in topics:
                match = "CONCEPT_CANDIDATE"
            elif any(a in title_normalized for a in aliases):
                match = "TITLE"
            elif any(a in content_normalized for a in aliases):
                match = "CONTENT"
            else:
                continue

            counts[source] += 1
            item = {
                "source": source,
                "doc_id": doc_id,
                "title": title,
                "source_url": url,
                "match_type": match,
                "review_status": review,
                "rights_status": rights,
                "evidence_status": "UNVERIFIED_CANDIDATE"
            }

            # Priorité aux correspondances dans le nom.
            if len(title_matches) < limit and match == "TITLE":
                title_matches.append(item)
            elif len(content_matches) < limit:
                content_matches.append(item)

        samples = (title_matches + content_matches)[:limit]

    return {
        "topic_id": topic_id,
        "counts": counts,
        "results": samples,
        "status": "EXPLORATORY_NOT_RAG_EVIDENCE",
        "catalog_database": "OFF_CAA_SQLITE",
        "human_review_required": True
    }
