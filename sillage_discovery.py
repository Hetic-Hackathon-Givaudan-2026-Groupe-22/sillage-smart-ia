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


@router.post("/discovery/qualify")
def qualify_candidate(market: str = Query(..., pattern="^(FR|US|JP|KR|AE)$"),
                      title: str = Query(..., min_length=1, max_length=300)):
    import os
    if os.getenv('SILLAGE_ENABLE_DISCOVERY_QUALIFICATION') != '1':
        raise HTTPException(503, 'Qualification disabled')
    from sillage_food_qualification import qualify
    path = data_dir() / "food_browser" / "candidates.sqlite"
    if not path.is_file():
        raise HTTPException(404, "Discovery store unavailable")
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        row = db.execute("SELECT payload FROM food_candidates WHERE market=? AND title=? ORDER BY observed_at DESC LIMIT 1", (market,title)).fetchone()
    if not row:
        raise HTTPException(404, "Candidate not found")
    try:
        result = qualify(title,market)
    except Exception:
        raise HTTPException(503, "Local Qwen qualification unavailable")
    return {"candidate":json.loads(row[0]),"qualification":result,
            "prediction_status":"NOT_VALIDATED_FOR_M1_M5"}
