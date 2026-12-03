"""Orchestration HTTP interne des trois agents SILLAGE.

Agent 1 : résultat du dernier cycle quotidien réellement calculé (M1 → M2/M3 gelés)
quand il existe pour ce concept/marché/mois ; sinon cas réel pré-calculé de démonstration.
"""
from sillage_cross_summary import cross_agent_summary
from sillage_daily_cycle import agent1_result, latest_cycle
import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, model_validator

router = APIRouter(prefix="/v1/sillage", tags=["SILLAGE — Orchestration"])


class SillageRequest(BaseModel):
    topic_id: str = Field(
        min_length=2, max_length=100,
        pattern=r"^[a-zA-Z0-9_\-.]+$"
    )
    country_iso2: str = Field(
        default="FR", pattern=r"^[A-Z]{2}$"
    )
    markets: list[str] = Field(
        default_factory=lambda: ["FR", "JP"],
        min_length=1, max_length=5
    )
    as_of_month: str | None = Field(
        default=None,
        pattern=r"^\d{4}-(0[1-9]|1[0-2])$",
        description="Vide : mois du dernier cycle automatique calculé."
    )
    question: str = Field(
        default="Analyser les signaux de tendance.",
        min_length=5, max_length=1000
    )

    @model_validator(mode="after")
    def validate_markets(self):
        if any(len(x) != 2 or not x.isalpha() or x != x.upper()
               for x in self.markets):
            raise ValueError("Marchés ISO2 en majuscules attendus")
        if len(set(self.markets)) != len(self.markets):
            raise ValueError("Marchés dupliqués")
        if self.country_iso2 not in self.markets:
            raise ValueError("country_iso2 doit être dans markets")
        if self.as_of_month is None:
            last = latest_cycle()
            self.as_of_month = last["as_of_month"] if last else "2026-10"
        return self


async def call_agent(client, path, payload, stage):
    try:
        response = await client.post(path, json=payload)
    except httpx.RequestError as exc:
        raise HTTPException(
            status_code=502,
            detail={"stage": stage, "error": str(exc)}
        ) from exc

    if response.status_code != 200:
        raise HTTPException(
            status_code=502,
            detail={
                "stage": stage,
                "upstream_status": response.status_code,
                "upstream_detail": response.text[:1200]
            }
        )

    try:
        return response.json()
    except ValueError as exc:
        raise HTTPException(
            status_code=502,
            detail={"stage": stage, "error": "Invalid JSON"}
        ) from exc


@router.post("/analyze")
async def analyze(q: SillageRequest, request: Request):
    # Transport ASGI local : aucun aller-retour HTTP externe.
    transport = httpx.ASGITransport(app=request.app)

    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://sillage.internal",
        timeout=180.0,
        headers={"x-sillage-api-key": request.headers.get("x-sillage-api-key", "")}
    ) as client:

        a1 = agent1_result(q.topic_id, q.country_iso2, q.as_of_month)
        if a1 is None:
            demo = await client.post(
                "/v1/agent1/demo/analyze",
                json={
                    "topic_id": q.topic_id,
                    "country_iso2": q.country_iso2,
                    "as_of_month": q.as_of_month,
                    "question": q.question,
                    "use_llm": False
                },
                headers={"x-sillage-api-key": request.headers.get("x-sillage-api-key", "")}
            )
            if demo.status_code == 200:
                a1 = demo.json()
            elif demo.status_code == 404:
                # Aucun événement M1 récent pour ce concept : aucune prévision fabriquée.
                a1 = {
                    "topic_id": q.topic_id, "country_iso2": q.country_iso2,
                    "as_of_month": q.as_of_month, "decision_final": None,
                    "execution_mode": "NO_M1_EVENT_IN_LATEST_CYCLE",
                    "m2_context": None, "m3_forecasts": None,
                    "human_decision_required": True,
                    "limitations": ["M1 n'a signalé aucune émergence récente pour ce concept : "
                                    "M2/M3 ne sont pas exécutés sans événement M1 réel."]
                }
            else:
                raise HTTPException(502, detail={"stage": "AGENT1_M1_M2_M3",
                                                 "upstream_status": demo.status_code,
                                                 "upstream_detail": demo.text[:1200]})

        a2 = await call_agent(
            client,
            "/v1/agent2/analyze",
            {
                "topic_id": q.topic_id,
                "as_of_month": q.as_of_month,
                "question": q.question,
                "use_llm": False
            },
            "AGENT2_M4"
        )

        a3 = await call_agent(
            client,
            "/v1/agent3/report",
            {
                "topic_id": q.topic_id,
                "markets": q.markets,
                "as_of_month": q.as_of_month,
                "question": q.question,
                "use_llm": False,
                "strict_historical": True,
                "top_k": 5
            },
            "AGENT3_M5"
        )

    for stage, payload in [
        ("AGENT1", a1),
        ("AGENT2", a2),
        ("AGENT3", a3)
    ]:
        if payload.get("topic_id") != q.topic_id:
            raise HTTPException(
                502, f"{stage}: topic_id incohérent"
            )
        if payload.get("as_of_month") != q.as_of_month:
            raise HTTPException(
                502, f"{stage}: as_of_month incohérent"
            )

    if a1.get("country_iso2") != q.country_iso2:
        raise HTTPException(502, "AGENT1: marché incohérent")

    return {
        "schema_version": "sillage_orchestrated_v1",
        "status": ("PARTIAL_NO_AGENT1_RESULT" if a1.get("execution_mode") == "NO_M1_EVENT_IN_LATEST_CYCLE" else "THREE_AGENTS_EXECUTED"),
        "topic_id": q.topic_id,
        "country_iso2": q.country_iso2,
        "markets_requested": q.markets,
        "markets_analyzed_m4": a2.get("markets_analyzed", []),
        "as_of_month": q.as_of_month,
        "agent1": a1,
        "agent2": a2,
        "agent3": a3,
        "cross_agent_summary": cross_agent_summary(a1, a2, a3),
        "execution_notes": [
            ("Agent 1 : cycle automatique " + a1["cycle_run_id"] + " (M1 puis M2/M3 gelés)."
             if a1.get("cycle_run_id") else
             "Agent 1 : démonstration sur cas réels pré-calculés."
             if a1.get("execution_mode", "").startswith("PRECOMPUTED") else
             "Agent 1 : aucun événement M1 récent pour ce concept."),
            "Agent 2 : analyse multi-marché de Google Trends.",
            "Agent 3 : sources structurées et RAG séparés.",
            "Les sorties ML ne sont pas des citations RAG.",
            "Aucune conclusion causale ou de vente."
        ],
        "human_decision_required": True
    }


@router.get("/latest")
def latest():
    """Dernier cycle automatique réussi : date, données utilisées et concepts signalés."""
    c = latest_cycle()
    if c is None:
        raise HTTPException(404, "Aucun cycle automatique calculé pour l'instant")
    return {
        "run_id": c["run_id"], "finished_utc": c["finished_utc"],
        "as_of_month": c["as_of_month"], "data_release": c["data_release"],
        "m1": c.get("m1"), "n_topics": c.get("n_topics"), "n_results": c.get("n_results"),
        "acquisition": c["steps"].get("acquisition"),
        "results": [
            {"topic_id": r["topic_id"], "country_iso2": r["country_iso2"],
             "decision_final": r.get("decision_final"),
             "classification": (r.get("m2_context") or {}).get("classification_global"),
             "forecast_m_plus_1": (r.get("m3_forecasts") or {}).get("M_plus_1"),
             "forecast_m_plus_3": (r.get("m3_forecasts") or {}).get("M_plus_3"),
             "forecast_m_plus_6": (r.get("m3_forecasts") or {}).get("M_plus_6")}
            for r in c["agent1"]["results"]
        ],
        "human_decision_required": True,
    }
