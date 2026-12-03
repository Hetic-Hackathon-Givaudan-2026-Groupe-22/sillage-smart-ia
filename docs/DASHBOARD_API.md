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
