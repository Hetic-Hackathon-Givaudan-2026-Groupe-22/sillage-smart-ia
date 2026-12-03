# Dashboard API v1

The existing single API exposes GET /v1/sillage/dashboard (topic_id,
country_iso2, offset, limit) and GET /v1/sillage/dashboard/{topic_id}/{country_iso2}.
Both read the last saved cycle without inference, network requests or training.
Existing /latest and /analyze summary now also expose M+1 and M+3.

The observed source URL and normalization scope come from Agent 1; the observed
index is joined only to the same market and scope in the saved M5 context.
Missing values remain null. Collection date is currently null because the
saved outputs do not establish it. Calculation date and observation month
are distinct. Product catalog matches are exploratory, not proof of ingredients.
The full detail includes M4 and M5 results and the original Agent 1 payload.
The V3 score is not a calibrated probability. No commercial certification.

In staging/production both existing access checks apply: configure the same
secret for SILLAGE_AGENT1_API_KEY and SILLAGE_SHARED_API_KEY; send it only
server-side. Do not expose the API publicly before a full security review.

Local acceptance, after safely synchronizing the PR files:
```bash
py -3.12 - <<'PY'
from fastapi.testclient import TestClient
from sillage_api import app
from sillage_daily_cycle import latest_cycle
c=latest_cycle()
assert c is not None
r=c["agent1"]["results"][0]
with TestClient(app) as client:
    x=client.get("/v1/sillage/dashboard",params={"limit":1})
    assert x.status_code==200,x.text
    y=client.get("/v1/sillage/dashboard/"+r["topic_id"]+"/"+r["country_iso2"])
    assert y.status_code==200,y.text
    d=y.json()
    assert d["m3"]["forecasts"]==r["m3_forecasts"]
    assert d["provenance"]["run_id"]==c["run_id"]
    print(d["topic_id"],d["country_iso2"],d["m3"]["forecasts"])
    print(d["observations"],d["m5"]["status"])
    print("DASHBOARD_OK")
PY
```
No history refresh or cloud deployment is performed by this change.


## Traceability extension
- m1_trace.market_event is the last event for the exact country and normalization
  scope in the saved detector CSV. The original m1 date is concept-level.
  No matching event means null, not zero and not a claim of no emergence.
- scores.m1_robust_z and m1_growth_ratio are statistical indicators.
  Growth ratio is not a percentage until multiplied by 100 for display.
- scores.m2_synthetic_ambiguity_risk_uncalibrated is the original saved M2
  ambiguity detector score, trained with synthetic ambiguity examples. It is
  not a business confidence score. Classification gate remains authoritative.
- scores.m3_v3_persistence_score and optional m3_v2 scores are uncalibrated.
  V2 scores and verified V2 hashes are preserved in newly computed cycles;
  older snapshots may lack them. No recomputation is required for the dashboard.
- The frozen GT150 technical CSV and its original assembly CSV do not contain
  a collection date. The latter can supply verified archive metadata, raw file,
  raw hash if recorded, batch and query. New auto releases can supply collected_at
  from their hash-verified original snapshot archive if the exact row is unique.
  The observation month and calculation date never stand in for collection date.
- No global confidence number is constructed. Missing scores remain null.
- M4 status describes availability, not commercial validation. Excluded markets
  and documentary provenance are returned separately.
