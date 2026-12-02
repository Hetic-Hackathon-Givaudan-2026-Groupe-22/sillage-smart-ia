# SILLAGE — Agent 2 : M4 inter-marchés (FR · US · JP · KR · AE)

**Branche :** `feat/agent2-m4` — **dossier :** `agent2_m4/` — **schéma :** `sillage_agent2_m4_v1`
Routeur FastAPI à monter dans **l'unique** application de l'équipe. Aucun réentraînement de M1/M2/M3.

## Ce que fait l'Agent 2
Pour un aliment et une date `as_of_month`, sur les séries **GT150 réelles** (147 aliments, 5 pays, 2019-01 → 2026-10) :
1. **Premier signal de hausse confirmé** par pays (algorithme M4 v0.1 de l'équipe, copié dans `m4_core.py`), avec sensibilité aux seuils 6/8/12 points.
2. **Décalages** entre le candidat meneur et chaque pays, en mois calendaires.
3. **Corrélation décalée** des variations mensuelles (lags −12…+12, ≥ 36 mois, r ≥ 0,30), indicative ; sinon `null`.
4. **Qwen3.5 (optionnel, `use_llm=true`)** rédige l'analyse à partir des seules preuves `[E1]…`. Contrôles : citations existantes, mois et nombres présents dans les preuves, couple pays ↔ mois exact, **aucune causalité**. Une relance, sinon texte déterministe.

Toutes les données utilisées sont **≤ `as_of_month`** (`rows_after_as_of_used = 0`). Les indices étant normalisés par pays, seules des **dates** sont comparées, jamais des niveaux.

## Routes
| Route | Rôle |
|---|---|
| `GET /v1/agent2/health` | GT150 trouvé, empreinte, Qwen configuré |
| `POST /v1/agent2/analyze` | `{"topic_id":"pistachio","as_of_month":"2026-10","use_llm":true,"question":""}` |

Sortie : `schema_version`, `topic_id`, `as_of_month`, `markets_analyzed`, `markets_excluded`, `lead_market_candidate` (nullable), `first_signals`, `lags` (unités + `evidence_ids`), `evidence` (datées, URL Google Trends), `limitations`, `data_provenance`, `analysis`, `causality_claimed:false`, `human_decision_required:true`. Exemple réel : `docs/EXEMPLE_REEL_PISTACHIO_2026-10.json`.

## Démarrer (Windows Git Bash, racine `sillage-ia`)
```bash
py -3.12 -m pip install -r agent2_m4/requirements.txt
py -3.12 -m pytest agent2_m4/tests -q
ollama pull qwen3.5:4b                     # pour use_llm=true
py -3.12 -m uvicorn agent2_m4.scripts.app_locale:app --port 8000   # recette locale → /docs
```
Intégration (Tech) dans l'unique `app = FastAPI()` :
```python
from agent2_m4.router import router as agent2_router
app.include_router(agent2_router)
```

## Tests (17, Qwen simulé)
Entrées réelles et format JSON ; as-of sans fuite (FR détecté en 2024-10 disparaît à as-of 2024-07) ; as-of invalide ; aliment/marché absents ; séries trop courtes ; corrélation forte mais non causale ; stabilité ; Qwen : réponse valide, invention + causalité → repli, mauvais couple pays-mois → relance, mélange corrélation / premier signal (erreur réelle de Qwen du 02/12) rejeté, Qwen indisponible.

## Métriques descriptives (147 aliments, as-of 2026-10) — `docs/METRIQUES_AGENT2.json`
143 aliments avec ≥ 2 marchés ; 97 avec un candidat meneur unique, dont **41 stables** sur les 3 seuils ; 177/355 corrélations décalées retenues ; 0 ligne postérieure à l'as-of ; ≈ 0,08 s par aliment sans LLM. **Aucune précision** : pas de vérité terrain de propagation.

## Limites
- Chronologie de signaux de recherche : **ni causalité, ni volume, ni vente**.
- La normalisation Google Trends de l'export couvre jusqu'à 2026-10 : analyse rétrospective, pas strictement prospective.
- Seuils non calibrés ; meneur souvent instable selon le seuil ; démarrages antérieurs à 2019 non visibles.
- Empreinte GT150 : identique au manifeste après conversion des fins de ligne (Git les normalise en LF).
- Prochaine étape (recommandation de l'équipe) : comparer M4 seul et M4 enrichi par les sorties M1/M2/M3 **recalculées as-of**, puis brancher l'Agent 1.
