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
