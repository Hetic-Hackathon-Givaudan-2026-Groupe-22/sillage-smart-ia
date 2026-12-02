from sillage_cross_summary import cross_agent_summary
"""Orchestration HTTP interne des trois agents SILLAGE."""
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
    as_of_month: str = Field(
        default="2026-10",
        pattern=r"^\d{4}-(0[1-9]|1[0-2])$"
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
        timeout=180.0
    ) as client:

        a1 = await call_agent(
            client,
            "/v1/agent1/demo/analyze",
            {
                "topic_id": q.topic_id,
                "country_iso2": q.country_iso2,
                "as_of_month": q.as_of_month,
                "question": q.question,
                "use_llm": False
            },
            "AGENT1_M1_M2_M3"
        )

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
        "status": "THREE_AGENTS_EXECUTED",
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
            "Agent 1 : démonstration sur cas réels pré-calculés.",
            "Agent 2 : analyse multi-marché de Google Trends.",
            "Agent 3 : sources structurées et RAG séparés.",
            "Les sorties ML ne sont pas des citations RAG.",
            "Aucune conclusion causale ou de vente."
        ],
        "human_decision_required": True
    }
