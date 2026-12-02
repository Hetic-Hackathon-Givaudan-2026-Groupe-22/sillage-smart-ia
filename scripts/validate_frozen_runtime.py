"""Recette réelle de l'inférence gelée Agent 1.

Utilise un événement M1 présent dans l'export local.
Ne fabrique pas d'observation et ne réentraîne aucun modèle.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pandas as pd
from fastapi.testclient import TestClient

from agent1_release.m1_input import selected_from_events
from agent1_release.settings import Settings
from sillage_api import app

AS_OF = "2026-10"
cfg = Settings.from_env()

print("===== SOURCES REELLES =====", flush=True)
print("Evenements M1 :", cfg.m1_events)
print("Source GT150 :", cfg.gt)

events = pd.read_csv(
    cfg.m1_events, encoding="utf-8-sig",
    low_memory=False
).to_dict("records")

gt_topics = set(
    pd.read_csv(
        cfg.gt, usecols=["topic_id"],
        low_memory=False
    )["topic_id"].dropna().astype(str).str.lower()
)

eligible = []

for row in events:
    clean = {
        key: None if pd.isna(value) else value
        for key, value in row.items()
    }
    try:
        selected = selected_from_events([clean], AS_OF)
    except ValueError:
        continue

    topic = str(selected.iloc[0]["topic_id"])
    if topic in gt_topics:
        eligible.append((topic, clean))

if not eligible:
    raise SystemExit(
        "ECHEC : aucun evenement M1 reel eligible "
        "ne correspond au GT150."
    )

eligible.sort(
    key=lambda item: (
        item[0] != "pistachio",
        item[0]
    )
)

topic, event = eligible[0]
print("Concept reel selectionne :", topic, flush=True)

headers = {}
if cfg.api_key:
    headers["x-sillage-api-key"] = cfg.api_key

print("===== INFERENCE GELEE M2 + M3 =====", flush=True)

client = TestClient(app)

response = client.post(
    "/v1/agent1/run",
    json={
        "as_of_month": AS_OF,
        "m1_events": [event],
        "question": "Valider les modeles geles",
        "use_llm": False
    },
    headers=headers
)

print("HTTP :", response.status_code)

if response.status_code != 200:
    print(response.text[:3000])
    raise SystemExit("ECHEC : route d'inference non validee")

data = response.json()

print("MODE :", data.get("mode"))
print("SOURCE M1 :", data.get("m1_event_source"))
print("RESULTATS :", data.get("n_market_results"))
print("SANS REENTRAINEMENT :", data["audit"].get("no_refit"))
print("EMPREINTES :", data["audit"].get("model_sha256"))

assert data["mode"] == "DYNAMIC_FROZEN_INFERENCE"
assert data["audit"]["no_refit"] is True
assert data["n_market_results"] >= 1
assert data["results"]

report = {
    "status": "PASS",
    "topic_id": topic,
    "as_of_month": AS_OF,
    "mode": data["mode"],
    "n_market_results": data["n_market_results"],
    "no_refit": data["audit"]["no_refit"],
    "model_sha256": data["audit"].get("model_sha256")
}

out = ROOT / "release_review" / "REAL_RUNTIME_E2E.json"
out.write_text(
    json.dumps(report, indent=2, ensure_ascii=False),
    encoding="utf-8"
)

print("\nINFERENCE REELLE GELEE : VALIDEE")
print("Rapport :", out)
print(
    "Attention : ce test valide la consommation d'un "
    "evenement M1 reel, pas l'execution du detecteur M1."
)
