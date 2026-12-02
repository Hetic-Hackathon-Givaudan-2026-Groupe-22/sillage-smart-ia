# Passation aux développeurs : unique API, trois agents

**Ce qui est livré ici : Agent 1 complet, regroupant M1 + M2 + M3.** Le code des agents 2 et 3 appartient à leurs responsables ; ce dossier n'essaie pas de les imiter.

## Étape technique unique

Monter **ce** routeur dans l'instance centrale de l'équipe :

```python
from agent1_release.router import router as agent1_router
app.include_router(agent1_router)
```

Ne monter **ni** `agent_v1.main.app` **ni** `agent1_release.central_api_example.app` dans une autre application. L'exemple central sert à tester l'Agent 1 localement seulement.

L'Agent 1 utilise comme entrée des détections **M1 authentiques**, produites par le détecteur déjà développé. Cette source est fournie via `SILLAGE_M1_EVENTS` ou dans le corps `m1_events` ; elle n'est pas simulée. Ensuite, le code lance directement les prédictions M2 V4.3 et M3 V1/V2/V3, sans réentraînement et avec signature vérifiée. Le routeur construit une synthèse par pays conforme à V3.1.

## Dépendances non négociables pour `/run`

- Source GT150 originelle intégrale : SHA `c52ad601...d751c13`.
- Modèle M2 V4.3 gelé : SHA `53323383...f04f` (fichier local `.joblib`).
- Poids M3 : `M3/release_final_20261202/frozen_models/` (déjà archivés dans le dépôt).
- Manifestes des modèles V2 et V3 (déjà publiés dans M3).
- Python 3.12 et dépendances de `requirements.txt`.

Les sorties de `preflight.py --strict` doivent toutes être conformes. **Une démo des 18 cas pré-calculés n'est pas une preuve du mode `/run`.**

## Routes

| Endpoint | Usage |
|---|---|
| `GET /v1/agent1/health` | Vérification de présence des composants ; ne remplace pas le préflight strict |
| `GET /v1/agent1/demo/cases` | Catalogue de 18 cas archivés |
| `POST /v1/agent1/demo/analyze` | Restitution sûre de l'un des 18 cas |
| `POST /v1/agent1/run` | Chaîne réelle M1 → M2 → M3 → V3.1 → synthèse humaine |

## Test d'intégration obligatoire

1. `python -m pytest agent1_release/tests -q` : vérification logicielle.
2. `python agent1_release/scripts/preflight.py --strict` : vérification des sources et modèles **réels**.
3. Lancer l'API centrale une fois puis exécuter `POST /v1/agent1/run` avec les 4 détecteurs M1 P0.
4. Archiver la réponse JSON et les empreintes des modèles. Vérifier 4 concepts M1 distincts et les décisions par marché.
5. Ajouter à la CI les tests `agent1_release/tests/` et un smoke test sur les données montées, sans réentraîner M2/M3.

## Déploiement

Le Dockerfile et le Compose fournis sont des **exemples d'exploitation**. L'équipe peut utiliser son Dockerfile FastAPI central existant ; il suffit d'installer les dépendances et d'inclure le routeur. En production, la clé `SILLAGE_AGENT1_API_KEY` est exigée, TLS et rate limiting sont délégués au reverse proxy/à l'API centrale, et les données hors Git sont montées en lecture seule. Des mises à jour des données Google Trends doivent former une nouvelle version ; aucun renormalisation silencieuse.

**Sens des résultats :** outil d'aide à la décision humaine ; M3 TEST23 atteint 4/5 critères et les alertes d'essoufflement (63,75 %) exigent revue.
