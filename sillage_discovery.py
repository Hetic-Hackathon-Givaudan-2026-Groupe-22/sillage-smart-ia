"""Read-only discovery endpoint, separate from validated predictions."""
import json
import sqlite3
from pathlib import Path
from fastapi import APIRouter, Query, HTTPException
from sillage_daily_cycle import data_dir
from pipeline_daily import releases

router = APIRouter(prefix="/v1/sillage", tags=["SILLAGE — Discovery"])

@router.get("/discovery")
def discovery(limit: int = Query(100, ge=1, le=500)):
    path = data_dir() / "food_browser" / "candidates.sqlite"
    rows = []
    if path.is_file():
        try:
            with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
                rows = db.execute("""
                    SELECT f.payload, f.observed_at
                    FROM food_candidates f
                    JOIN (SELECT market,title,MAX(observed_at) AS latest
                          FROM food_candidates GROUP BY market,title) x
                    ON f.market=x.market AND f.title=x.title AND f.observed_at=x.latest
                    ORDER BY f.observed_at DESC, f.market, f.title LIMIT ?
                """, (limit,)).fetchall()
        except sqlite3.Error as exc:
            raise HTTPException(503, "Discovery store unavailable") from exc
    return {"status": "OK" if rows else "NO_CANDIDATES_AVAILABLE",
            "latest_validated_release": releases.latest(),
            "candidates": [{**json.loads(payload), "observed_at": observed,
                            "prediction_status": "NOT_VALIDATED_FOR_M1_M5"}
                           for payload, observed in rows],
            "human_decision_required": True}
