# Contrat d'intégration Agent 1 dans la FastAPI unique

## Rôle

L'Agent 1 produit une **aide à la décision humaine** à partir de trois modules :
M1 détecte des émergences, M2 V4.3 classe `buzz` / `tendance` / indéterminé, M3 V1/V2/V3 prévoit l'intérêt relatif sur six mois et gère incertitudes/abstentions V3.1.

## Routes montables

| Route | Mode | Fonction |
|---|---|---|
| `GET /v1/agent1/health` | toutes | Inventaire dépendances, disponibilité runtime |
| `GET /v1/agent1/demo/cases` | archive | Catalogue des 18 cas réels |
| `POST /v1/agent1/demo/analyze` | archive | Présentation d'une ancienne décision traçable |
| `POST /v1/agent1/run` | **dynamique** | Signaux M1 authentiques → inférence M2 → M3 → contrat métier |

`POST /run` accepte `as_of_month='2026-10'`, `question`, `top_k`, `use_llm=false`, et `m1_events` optionnel. Avec `m1_events` omis, il lit le CSV M1 dont le chemin est défini dans `SILLAGE_M1_EVENTS`.

Exemple de `m1_events` conforme :

```json
{"as_of_month":"2026-10", "m1_events":[
  {"ingredient":"matcha","country":"FR","date":"2026-05-01","source":"google_trends_ui",
    "is_new_emergence":true,"is_synthetic":false}
], "use_llm":false}
```

Ce JSON n'est **qu'un exemple de forme de requête**, pas un nouvel événement observé : pour les vraies requêtes, transmettre les données du détecteur M1.

## Sortie

`/run` retourne `results[]` (une ligne par marché), `audit` (hash modèles, exclusions, source GT150, absence de refit), `m1_event_source`, `execution_mode`, `human_decision_required=true`, et `schema_version`.

Dans chaque résultat : `decision_final`, `analysis_deterministic`, `m1_detection`, `m2_context`, `m3_forecasts`, `m3_disagreements`, `observed_source`, `documents_retrieved`, `limitations`, `scores_are_calibrated=false` et `business_certified=false`.

Les conclusions possibles sont : `MAINTIEN_RELATIF_PROBABLE_6M`, `RISQUE_ESSOUFFLEMENT_A_VERIFIER`, `ABSTENTION_QUALITE`, `REVUE_M2_NON_VALIDEE`, `REVUE_INCERTITUDE`, éventuellement `REVUE_MODELES_CONTRADICTOIRES`. L'API n'affirme jamais la durée exacte ou les ventes.

## Contrôle anti-fuite et signatures

Les observations GT150 sont filtrées à `period_start <= as_of`. Aucune cible future n'est lue lors de l'inférence. Les modèles M2/M3 et les données ont une empreinte immuable; si un hash ne correspond pas, le moteur **refuse** le chargement. Les modèles sont chargés **sans `fit()`**.

La classification M2 est **globale par concept**, M3 par marché. Les données synthétiques M2 ont été utilisées historiquement pour l'incertitude du classifieur gelé, mais **ne sont jamais injectées dans M3**. Le score de maintien est un score non calibré, pas un pourcentage de chances de réussite.

## Intégration équipe

```python
from agent1_release.router import router as agent1_router
app.include_router(agent1_router)
```

L'instance `app` provient de la **FastAPI centrale de l'équipe**, sur laquelle les routeurs des Agents 2 et 3 sont également inclus. **Ne pas ajouter une seconde instance FastAPI au déploiement commun.**

## Version et limites

Version d'Agent 1 : `1.0.0-hackathon`. Données temporelles figées jusqu'à octobre 2026, index de recherche Google Trends normalisé rétrospectivement, pas de garantie de marché. Tests TEST23 consommés : aucune optimisation ni retest sur ce même ensemble.
