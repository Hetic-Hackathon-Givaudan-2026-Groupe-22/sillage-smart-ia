"""API centrale SILLAGE IA — Agents 1, 2 et 3."""
from fastapi import FastAPI
from agent1_release.router import router as agent1_router
from agent2_m4.router import router as agent2_router
from agent3_m5.router import router as agent3_router

app = FastAPI(
    title="SILLAGE IA — Givaudan",
    description=(
        "API unifiée : détection, classification, "
        "prévision, analyse cross-market et RAG."
    ),
    version="1.0.0",
)

app.include_router(agent1_router)
app.include_router(agent2_router)
app.include_router(agent3_router)

@app.get("/health", tags=["System"])
def health():
    return {
        "status": "ok",
        "service": "sillage-ia",
        "agents": ["agent1", "agent2", "agent3"],
    }

# Orchestration des trois agents
from sillage_orchestrator import router as orchestration_router
app.include_router(orchestration_router)

from sillage_chat import router as chat_router
app.include_router(chat_router)

from sillage_discovery import router as discovery_router
app.include_router(discovery_router)

from sillage_dashboard import router as dashboard_router
app.include_router(dashboard_router)


# A single external key, shared across the three internal routers.
# Health remains public; no data or model endpoint is public in production.
import os
import hmac
from fastapi import Request
from fastapi.responses import JSONResponse

@app.middleware("http")
async def protect_api(request: Request, call_next):
    production = os.getenv("SILLAGE_ENV", "development").lower() in ("production", "staging")
    keys = [os.getenv(k, "") for k in ("SILLAGE_SHARED_API_KEY", "SILLAGE_AGENT1_API_KEY", "SILLAGE_AGENT2_API_KEY")]
    if request.url.path.startswith("/v1/"):
        if production and (not all(keys) or len(set(keys)) != 1):
            return JSONResponse({"detail":"Unified API key configuration required"},status_code=503)
        if any(keys):
            supplied = request.headers.get("x-sillage-api-key", "")
            if not all(hmac.compare_digest(supplied,k) for k in keys if k):
                return JSONResponse({"detail":"API key required"},status_code=401)
    return await call_next(request)
