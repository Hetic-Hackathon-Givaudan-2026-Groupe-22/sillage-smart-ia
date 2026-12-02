# SILLAGE — Contrat d'intégration technique : exactement UNE FastAPI

## Architecture

**Une application** `app=FastAPI()` et des routeurs indépendants :

```python
from fastapi import FastAPI
from agent1_release.router import router as agent1_router
from agent2_m4.router import router as agent2_router  # après livraison Data
from agent3_m5.router import router as agent3_router
app=FastAPI(title='SILLAGE - API IA unifiée')
app.include_router(agent1_router)
app.include_router(agent2_router)
app.include_router(agent3_router)
```

En date de la remise M5, `agent2_m4` n'est pas encore implémenté dans `main`. Le fichier `equipe_tech/api_unique_example.py` ne monte donc que les deux routeurs disponibles et le dit explicitement. Les modes `central_api_example` et `api_unique_example` sont **des exemples locaux**, pas deux APIs à déployer.

## Routes et versions

- `GET /health` : état global, modèles/indices disponibles, état des dépendances.
- Agent 1 : `GET /v1/agent1/health`, `POST /v1/agent1/run` (inf M1/M2/M3 gelée, as-of 2026-10).
- Agent 2 : `GET /v1/agent2/health`, `POST /v1/agent2/analyze` (M4 calculé par Data).
- Agent 3 : `GET /v1/agent3/health`, `POST /v1/agent3/report` (retrieval documentaire + Qwen 3.5).
- `POST /v1/analyze` : **à réaliser par Tech** pour assembler les trois agents; renvoyer erreurs partielles explicitement et conserver les résultats disponibles.

## Une requête orchestrée

1. Valider `topic_id`, pays, `as_of_month`, requête et droits d'accès.
2. Obtenir Agent 1 : réutiliser modèles gelés et résultats M1 réels, en **interne**.
3. Obtenir Agent 2 : traiter la même date et le même concept, stocker justifications et limites.
4. Agent 3 : fournir les données des Agents 1/2 **internes**, chercher passages et interroger Qwen.
5. Répondre avec `request_id`, identifiants de modèles, dates des sources, citations vérifiables, statuts des sous-agents et décision réservée à l'humain.

Éviter d'accepter comme « vérités » les payloads d'Agent 1 ou 2 arbitrairement fournis par un client public. Les appeler comme fonctions Python internes ou utiliser un bus de confiance. **Une seule FastAPI**, pas trois microservices obligatoires.

## Déploiement

- Verrouiller les dépendances Python et version Docker, conserver le manifeste des modèles.
- Définir `SILLAGE_ENV=production` et les secrets (clé de l'Agent1 et `SILLAGE_SHARED_API_KEY` à harmoniser via la gateway).
- Exiger HTTPS au proxy, auth des routes, quotas, taille des payloads, timeout Qwen, logs sans secrets ni données privées.
- Monter les volumes de modèles et documents en lecture seule quand possible. Ne pas committer GT150 brut si droits non validés, corpus privé, `.env`, clés, index.
- Le fournisseur Qwen local peut être Ollama; s'il est hébergé, accord de transfert de documents préalable.
- Distinguer `/ready` (toutes dépendances nécessaires opérationnelles) et `/health` (processus en marche), ne pas cacher un index RAG vide.
- En cas d'échec Qwen : ne jamais fabriquer une réponse; retourner des preuves retrouvées et le statut `LLM_RESPONSE_NOT_VERIFIED` ou une erreur contrôlée.

## Recette d'acceptation

- Agent1 `/run` HTTP 200 sur vrai GT150 et M2 `.joblib` gelé ; vérifier SHA et as-of.
- Agent2 produit un résultat réel daté, calculé seulement sur les séries M4 utilisables.
- Agent3 apporte citations exactes, droits et dates ; n'envoie pas de documents à un tiers sans accord.
- `/v1/analyze` fusionne les trois et résiste aux échecs d'un agent.
- Test sécurité (absence de clé en production, contrôle d'accès, injection dans documents, volumes, timeout).
- Tests de contrat JSON et revue finale Tech/Product.

## Statut au 2 décembre 2026

- Agent1 déjà livré dans `main` et inférence locale validée par Swagger.
- Agent3 M5 fourni ici comme **socle testé sur cas unitaires**; le corpus réel OFF/CAA et les appels réels Qwen restent à effectuer.
- Agent2 M4 reste à développer et tester par l'équipe Data.
- Déploiement final de trois agents ensemble **non encore attesté**.
