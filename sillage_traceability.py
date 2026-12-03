"""Read-only traceability helpers. Never infer missing scores or dates."""
import csv
import math
from sillage_daily_cycle import cycles_dir

def number(value):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (ValueError, TypeError):
        return None

def m1_index(cycle):
    path = cycles_dir() / cycle["run_id"] / "m1_signals_all.csv"
    index = {}
    if not path.is_file():
        return index
    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            month = row.get("date", "")[:7]
            if (not month or month > cycle["as_of_month"]
                or row.get("is_synthetic", "").lower() not in ("false","0")
                or row.get("is_new_emergence", "").lower() not in ("true","1")):
                continue
            key = (row.get("ingredient"), row.get("country"), row.get("normalization_scope"))
            event = {"date":row["date"], "robust_z":number(row.get("robust_z")),
                     "growth_lag":number(row.get("growth_lag")),
                     "observed_index":number(row.get("value")),
                     "baseline_past_median":number(row.get("baseline_past_median"))}
            index.setdefault(key, []).append(event)
    return index

def m1_trace(cycle, result, index):
    scope = (result.get("observed_source") or {}).get("normalization_scope")
    events = index.get((result["topic_id"],result["country_iso2"],scope), []) if scope else []
    latest = max(events,key=lambda e:e["date"]) if events else None
    params = (cycle.get("m1") or {}).get("parameters") or {}
    return {"topic_level_last_detection_date":(result.get("m1_detection") or {}).get("last_detection_date"),
            "market_event":latest, "market_event_count":len(events),
            "market_event_status":"FOUND_IN_SAVED_M1_SIGNALS" if latest else "NO_MATCHING_SAVED_EVENT",
            "parameters":params,
            "score_note":"Robust Z is a statistical deviation, growth_lag is a ratio, not a probability."}

def model_scores(result, trace, cycle):
    m2_rows = [r for r in (cycle.get('agent1', {}).get('audit') or {}).get('m2_by_topic', [])
               if r.get('topic_id') == result['topic_id'] and r.get('as_of_month') == cycle['as_of_month']]
    m2 = m2_rows[0] if len(m2_rows) == 1 else {}
    return {"m1_robust_z":(trace.get("market_event") or {}).get("robust_z"),
            "m1_growth_ratio":(trace.get("market_event") or {}).get("growth_lag"),
            "m2_synthetic_ambiguity_risk_uncalibrated":number(m2.get("risque_ambiguite_synthetique_non_calibre")),
            "m2_qa_signal":m2.get("qa_signal"),
            "m3_v3_persistence_score":result.get("score_v3_uncalibrated"),
            "m3_v2":result.get("m3_v2_scores"),
            "scores_are_calibrated_probabilities":False,
            "global_confidence_score":None}
