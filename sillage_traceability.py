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


def acquisition_index(cycle):
    """Trace raw GT rows only from a verified source archive; no guessed date."""
    import json
    from datetime import date
    from pipeline_daily import releases
    from sillage_daily_cycle import data_dir
    rel = cycle.get("data_release") or {}
    month = cycle["as_of_month"]
    try:
        if rel.get("kind") == "FROZEN_GT150":
            path = releases.frozen_gt().parent / "01_ALL_66889_WITH_SOURCE_QA.csv"
            expected = "ad4dc8688601da8b40adf7402993b79ed001e34f48788a4acf533cbe79bee5a0"
        elif rel.get("kind") == "AUTO_RELEASE":
            manifest = json.loads((releases.releases_dir()/month/"release.json").read_text(encoding="utf-8"))
            if manifest.get("status") != "PUBLISHED" or manifest.get("sha256") != rel.get("sha256"):
                return {}
            expected = manifest["snapshot_sha256"]
            if len(expected)!=64 or any(c not in "0123456789abcdef" for c in expected):
                return {}
            path = data_dir()/"archive"/(expected+".csv")
        else:
            return {}
        if not path.is_file() or releases.sha256(path) != expected:
            return {}
        index = {}
        with path.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                if row.get("period_start","")[:7] != month or row.get("is_synthetic","").lower() not in ("false","0","no"):
                    continue
                key = (row.get("topic_id"),row.get("country_iso2"),row.get("normalization_scope_id") or row.get("normalization_scope"),row.get("source_url"))
                collected = row.get("collected_at")
                if collected:
                    try:
                        date.fromisoformat(collected[:10])
                    except ValueError:
                        collected = None
                entry = {"collection_date":collected or None,"source_archive_sha256":expected,
                         "raw_file":(row.get("raw_file") or "").replace("\\","/").rsplit("/",1)[-1] or None,"raw_sha256":row.get("raw_sha256") or None,
                         "batch_id":row.get("batch_id") or None,"provider":row.get("provider") or row.get("source"),
                         "query_original":row.get("query_original") or None,"value":number(row.get("value"))}
                index.setdefault(key,[]).append(entry)
        return index
    except (OSError,ValueError,TypeError,KeyError):
        return {}

def acquisition_trace(result, observed_index, index):
    source = result.get("observed_source") or {}
    key = (result["topic_id"],result["country_iso2"],source.get("normalization_scope"),source.get("url"))
    rows = [r for r in index.get(key,[]) if r.get("value") is not None and observed_index is not None and abs(r["value"]-observed_index)<=0.00005]
    if len(rows) != 1:
        return {"collection_date":None,"collection_date_status":"NO_UNIQUE_VERIFIED_SOURCE_ROW"}
    row = dict(rows[0])
    row.pop("value",None)
    row["collection_date_status"] = "SOURCE_RECORDED" if row["collection_date"] else "NOT_RECORDED_IN_SOURCE"
    return row
