"""Catalogue structuré OFF/CAA en lecture seule sur les sources."""
import json
import sqlite3
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parent / "data"
STAGING = ROOT / "staging"
DB = ROOT / "catalog.sqlite3"

def build():
    conn = sqlite3.connect(DB)
    stats = Counter()

    try:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS candidates (
                source TEXT NOT NULL,
                doc_id TEXT NOT NULL,
                title TEXT,
                content TEXT,
                source_url TEXT,
                rights_status TEXT,
                review_status TEXT,
                topic_ids TEXT,
                markets TEXT,
                metadata_json TEXT,
                PRIMARY KEY (source, doc_id)
            )
        """)

        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_candidates_source "
            "ON candidates(source)"
        )

        conn.execute("DELETE FROM candidates")

        for source, filename in [
            ("OFF", "off_candidates.jsonl"),
            ("CAA", "caa_candidates.jsonl"),
        ]:
            path = STAGING / filename
            if not path.is_file():
                raise FileNotFoundError(path)

            with path.open(encoding="utf-8") as f:
                batch = []

                for line in f:
                    if not line.strip():
                        continue

                    record = json.loads(line)

                    batch.append((
                        source,
                        record.get("doc_id"),
                        record.get("title"),
                        record.get("content"),
                        record.get("source_url"),
                        record.get("rights_status"),
                        record.get("review_status"),
                        json.dumps(
                            record.get("topic_ids", []),
                            ensure_ascii=False
                        ),
                        json.dumps(
                            record.get("markets", []),
                            ensure_ascii=False
                        ),
                        json.dumps(
                            record, ensure_ascii=False
                        ),
                    ))

                    stats[source] += 1

                    if len(batch) >= 500:
                        conn.executemany(
                            "INSERT OR REPLACE INTO candidates "
                            "VALUES (?,?,?,?,?,?,?,?,?,?)",
                            batch
                        )
                        batch.clear()

                if batch:
                    conn.executemany(
                        "INSERT OR REPLACE INTO candidates "
                        "VALUES (?,?,?,?,?,?,?,?,?,?)",
                        batch
                    )

        conn.commit()

        actual = conn.execute(
            "SELECT source, COUNT(*) FROM candidates "
            "GROUP BY source"
        ).fetchall()

        print("===== CATALOGUE M5 =====")
        print("Base :", DB)
        print("Lignes lues :", dict(stats))
        print("Lignes stockees :", dict(actual))
        print("Total :", sum(n for _, n in actual))

        expected = {"OFF": 65150, "CAA": 11680}
        assert dict(actual) == expected, (
            "Effectifs differents des sources auditees"
        )

        print("RESULTAT : CATALOGUE REEL CONSTRUIT")

    finally:
        conn.close()

if __name__ == "__main__":
    build()
