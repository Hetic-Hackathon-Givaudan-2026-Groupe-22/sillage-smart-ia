from fastapi.testclient import TestClient
from sillage_api import app

def test_unified_auth(monkeypatch):
    monkeypatch.setenv("SILLAGE_ENV","production")
    keys=("SILLAGE_SHARED_API_KEY","SILLAGE_AGENT1_API_KEY","SILLAGE_AGENT2_API_KEY")
    for k in keys:monkeypatch.delenv(k,raising=False)
    with TestClient(app) as c:
        assert c.get("/health").status_code==200
        assert c.get("/v1/sillage/discovery").status_code==503
        for k in keys:monkeypatch.setenv(k,"unit-test-key")
        for path in ("/v1/sillage/latest","/v1/sillage/discovery","/v1/sillage/dashboard","/v1/agent3/health"):
            assert c.get(path).status_code==401
        assert c.post("/v1/sillage/analyze",json={}).status_code==401
        assert c.post("/v1/sillage/chat",json={}).status_code==401
        assert c.get("/v1/agent3/health",headers={"x-sillage-api-key":"unit-test-key"}).status_code==200
        monkeypatch.setenv(keys[2],"different")
        assert c.get("/v1/agent3/health",headers={"x-sillage-api-key":"unit-test-key"}).status_code==503
