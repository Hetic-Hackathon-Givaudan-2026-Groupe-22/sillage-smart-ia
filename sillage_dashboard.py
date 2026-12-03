"""Read-only dashboard projection of the last real M1–M5 cycle."""
from fastapi import APIRouter, Depends, HTTPException, Query
from agent1_release.router import require_access as require_agent1
from agent3_m5.router import require_access as require_shared
from sillage_daily_cycle import latest_cycle
from agent3_m5.catalog_search import search_catalog
from sillage_traceability import m1_index, m1_trace, model_scores, acquisition_index, acquisition_trace

router = APIRouter(prefix="/v1/sillage", tags=["SILLAGE Dashboard"],
                   dependencies=[Depends(require_agent1), Depends(require_shared)])

def forecast_fields(result):
    f = result.get("m3_forecasts") or {}
    return {f"M_plus_{h}": f.get(f"M_plus_{h}") for h in (1, 3, 6)}

def module_result(cycle, agent, topic):
    value = cycle.get(agent, {}).get(topic)
    if not value:
        return {"status": "NOT_AVAILABLE"}
    if value.get("status") == "ERROR":
        return {"status": "ERROR"}
    if value.get("topic_id") != topic or value.get("as_of_month") != cycle["as_of_month"]:
        return {"status": "INCONSISTENT_RESULT"}
    return value

def card(cycle, result, detail=False, signal_index=None, source_index=None):
    topic, market = result["topic_id"], result["country_iso2"]
    a2 = module_result(cycle, "agent2", topic)
    a3 = module_result(cycle, "agent3", topic)
    gt = a3.get("google_trends_context") or {}
    observed = result.get("observed_source") or {}
    scope = observed.get("normalization_scope")
    series = [s for s in gt.get("series", [])
              if s.get("country_iso2") == market and scope
              and s.get("normalization_scope_id") == scope]
    last = series[0] if len(series) == 1 else {}
    catalog = a3.get("catalog_context") or {}
    forecasts = forecast_fields(result)
    trace = m1_trace(cycle, result, signal_index if signal_index is not None else m1_index(cycle))
    acquisition = acquisition_trace(result, last.get("last_index"), source_index if source_index is not None else acquisition_index(cycle))
    out = {
        "topic_id": topic, "country_iso2": market,
        "as_of_month": cycle["as_of_month"],
        "decision_final": result.get("decision_final"),
        "m1": result.get("m1_detection"),
        "m1_trace": trace,
        "scores": model_scores(result, trace, cycle),
        "m2": result.get("m2_context"),
        "m3": {"forecasts": forecasts, "score_v3_uncalibrated": result.get("score_v3_uncalibrated"),
               "scores_are_calibrated": False, "disagreements": result.get("m3_disagreements")},
        "observations": {"last_index": last.get("last_index"), "last_month": last.get("last_month"),
                         "last_6_months": last.get("last_6_months", []),
                         "normalization_scope": scope, "source_url": observed.get("url"),
                         "source_observation_month": observed.get("as_of"),
                         **acquisition, "index_unit": "relative_search_interest_0_100"},
        "m4": {"status": a2.get("status") or "ANALYSIS_AVAILABLE", "lead_market_candidate": a2.get("lead_market_candidate"),
               "markets_analyzed": a2.get("markets_analyzed", []),
               "markets_excluded": a2.get("markets_excluded", [])},
        "m5": {"status": a3.get("status"), "catalog_status": catalog.get("status"),
               "catalog_counts": catalog.get("counts"),
               "provenance_audit": a3.get("provenance_audit"), "documentary_citations": a3.get("citations", [])},
        "provenance": {"run_id": cycle["run_id"], "calculated_utc": cycle["finished_utc"],
                       "data_release": cycle.get("data_release"),
                       "m1_version": (cycle.get("m1") or {}).get("model_version"),
                       "model_sha256": (cycle.get("agent1", {}).get("audit") or {}).get("model_sha256"),
                       "m1_event_sha256": cycle.get("agent1", {}).get("m1_event_sha256"),
                       "execution_mode": result.get("execution_mode"),
                       "business_certified": result.get("business_certified", False)},
        "limitations": result.get("limitations", []),
        "human_decision_required": True,
    }
    if detail:
        # Live catalog context is separate from the historical saved cycle.
        try:
            out["m5"]["current_catalog"] = search_catalog(topic, limit=5)
        except FileNotFoundError:
            out["m5"]["current_catalog"] = {"status": "CATALOG_UNAVAILABLE"}
        out["m4"]["full_result"] = a2
        out["m5"]["full_result"] = a3
        out["m5"]["unique_candidate_counts"] = catalog.get("unique_candidate_counts")
        out["m5"]["results_by_source"] = catalog.get("results_by_source")
        out["m5"]["catalog_historical_availability_verified"] = catalog.get("historical_availability_verified", False)
        out["m5"]["associated_products"] = [
            {**p, "ingredient_presence_verified": False}
            for p in catalog.get("results", [])]
        out["agent1_full_result"] = result
    return out

@router.get("/dashboard")
def dashboard(topic_id: str | None = Query(None, max_length=100),
              country_iso2: str | None = Query(None, pattern="^(FR|US|JP|KR|AE)$"),
              offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=250)):
    c = latest_cycle()
    if not c:
        raise HTTPException(404, "No calculated cycle")
    rows = [r for r in c["agent1"]["results"]
            if (topic_id is None or r["topic_id"] == topic_id)
            and (country_iso2 is None or r["country_iso2"] == country_iso2)]
    signals = m1_index(c)
    sources = acquisition_index(c)
    return {"schema_version": "sillage_dashboard_v1", "run_id": c["run_id"],
            "as_of_month": c["as_of_month"], "total": len(rows),
            "offset": offset, "limit": limit,
            "results": [card(c, r, signal_index=signals, source_index=sources) for r in rows[offset:offset+limit]],
            "discovery_is_not_prediction": True}

@router.get("/dashboard/{topic_id}/{country_iso2}")
def dashboard_detail(topic_id: str, country_iso2: str):
    c = latest_cycle()
    if not c:
        raise HTTPException(404, "No calculated cycle")
    for r in c["agent1"]["results"]:
        if r["topic_id"] == topic_id and r["country_iso2"] == country_iso2:
            return card(c, r, detail=True)
    raise HTTPException(404, "No calculated result for this concept and market")
