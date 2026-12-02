# Livraison Agent 1 — checklist finale du responsable technique

## Avant le merge

- [ ] `git diff --cached --check` sans erreur ; seuls `agent1_release/` (et éventuellement les correctifs revue de l'équipe) sont nouveaux.
- [ ] Les sources `M2/SILLAGE_M2_V4/v43/run_v43.py`, `M3/persistance_v2/src/predict_agent.py`, `M3/optimisation_v3/src/enrichir_agent_v3.py`, `M3/pretest_v31/src/consolider_agent.py` sont présentes.
- [ ] `py -3.12 -m pytest agent1_release/tests/test_agent1_api.py -q` : tous les tests passent.
- [ ] `py -3.12 agent1_release/scripts/preflight.py --strict` : `AGENT1_FULL_RUNTIME_READY` — implique le modèle M2 gelé et la source GT150 originelle.
- [ ] `POST /v1/agent1/run` sur les **événements officiels M1 P0** produit une sortie sans `fit()` et sans erreur M2/M3 ; conserver la réponse et un manifeste SHA.
- [ ] `POST /v1/agent1/demo/analyze` renvoie un cas Matcha/FR sourcé, et `unknown` retourne 404.
- [ ] L'Agent 1 est monté dans **l'instance centrale `app=FastAPI()`**, sans duplicate `/health`.
- [ ] Les routes des Agents 2 et 3 seront branchées par leurs responsables.

## Avant de publier une URL

- [ ] Clé API longue et non présente dans Git (`SILLAGE_ENV=production` + `SILLAGE_AGENT1_API_KEY`).
- [ ] HTTPS devant l'API centrale, restriction d'accès aux démonstrations, rate limit et logs sans secrets.
- [ ] Le conteneur ne contient pas les cibles/labels du TEST23 ni d'export brut public non autorisé.
- [ ] Seuls les documents OFF/CAA **authentiques**, datés, légitimes et citables ont été ingérés, si le RAG est activé.
- [ ] Les taux TEST23 sont affichés correctement : V3 maintien 93,6 %, essoufflement 63,8 % ; 4/5 critères atteints.

## Commandes de vérification manuelle

```bash
py -3.12 -m pytest agent1_release/tests/test_agent1_api.py -q
py -3.12 agent1_release/scripts/preflight.py --strict
py -3.12 -m uvicorn agent1_release.central_api_example:app --host 127.0.0.1 --port 8000
```

Dans un second terminal :

```bash
curl -s http://127.0.0.1:8000/v1/agent1/health
curl -s -X POST http://127.0.0.1:8000/v1/agent1/run \
  -H 'Content-Type: application/json' -d '{"as_of_month":"2026-10"}'
```

Sur serveur de production, ajouter le header `X-Sillage-Api-Key` au `curl`.

## Statut de conformité

Les **tests d'intégration de l'API** passent dans le paquet. Le contrôle final du chemin dynamique sur le PC de l'équipe reste obligatoire, car le fichier du modèle M2 original et la source GT150 ne sont pas inclus dans le ZIP de cette mise à jour. Un refus par le `preflight` indique un élément de déploiement manquant, **pas** qu'il faut réentraîner le modèle.
