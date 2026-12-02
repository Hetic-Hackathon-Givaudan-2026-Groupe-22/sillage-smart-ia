# SILLAGE : livraison commune et integration des trois agents

**Regle : UNE SEULE FastAPI** pour Agent1 (M1+M2+M3), Agent2 (M4), Agent3 (M5/RAG).

Le dépôt Product utilise Next.js/NestJS/PostgreSQL et un contrat `ia/openapi.yaml`. L'équipe Tech reste propriétaire de l'application FastAPI centrale et du `POST /v1/analyze` ou de son équivalent contractuel : il faut réutiliser les endpoints déjà contractuels et ne pas imposer un chemin incompatible.

## Étape A - accepter les PR

1. `main` contient Agent1 et les modèles gelés. Vérifier le manifeste et la recette `/v1/agent1/run` HTTP 200 déjà obtenue en local.
2. Après fusion M4 : vérifier `agent2_m4/router.py` ou régler `SILLAGE_AGENT2_ROUTER=pkg.module:router`.
3. Après fusion M5 : charger le corpus réel OFF/CAA approuvé, exécuter ingestion+indexation Chroma, Qwen3.5:4b local.
4. Ne pas importer les endpoints de demo `central_api_example` séparément : on n'importe que `router`.

## Étape B - tester une unique application

```bash
py -3.12 -m pip install -r agent1_release/requirements.txt
py -3.12 -m pip install -r agent3_m5/requirements.txt
py -3.12 -m pip install -r agent3_m5/requirements-vector.txt
py -3.12 -m pytest agent3_m5/tests pipeline_daily/tests -q
export SILLAGE_REQUIRE_AGENT2=true   # uniquement apres depot M4
py -3.12 -m uvicorn equipe_tech.api_unique_example:app --host 127.0.0.1 --port 8000
```

`SILLAGE_REQUIRE_AGENT2=true` bloque le démarrage si M4 manque : c'est voulu pour ne pas annoncer une livraison des trois agents alors qu'il n'y en a que deux.

## Étape C - contracter la sortie globale

Le routeur M4 doit fournir `topic_id`, `as_of_month`, `markets`, `evidence`, `method`, `uncertainties`, `human_decision_required`. M5 reçoit les résultats **validés côté serveur** des deux agents et les documents retrouvés.

Toute requête globale doit spécifier `request_id`, provenance des données et modèles, `as_of_month`, statuts par agent, citations, avertissements, verdict prudent, revue humaine obligatoire. Ne jamais confondre indice GT, prévision et ventes.

L'API globale n'est pas considérée deployée ni testée de bout en bout tant que M4 n'est pas fusionné, le corpus M5 n'est pas chargé, Qwen n'a pas répondu sur documents réels et l'orchestrateur Tech n'a pas passé la recette.

## Étape D - collecte continue

Le cron/job **n'appartient pas aux workers FastAPI**. Il importe les exports d'un fournisseur autorisé vers SQLite privé (voir `pipeline_daily/`). Une fois de nouvelles données validées, l'orchestrateur Tech peut exposer `POST /pipeline/run` pour rafraîchir les analyses opérationnelles, sans modifier M2/M3 gelés.

## Liste finale de recette (à signer)

| Contrôle | Attendu |
|---|---|
| Agent1 | Prédiction réelle et contrôle d'empreintes sur les artefacts M2/M3 gelés |
| Agent2 | Résultats M4 datés et calculés sans futur, abstentions explicites |
| M5 index | `n_chunks > 0`, `errors = []`, Chroma source SHA identique à JSONL |
| Qwen local | Sortie JSON avec au moins une citation existante et vérifiable |
| Documents futurs | Non présents dans un backtest antérieur à la date de publication |
| Sécurité | Clé API / reverse proxy HTTPS / timeouts / secrets hors git |
| API unique | Un seul Swagger avec routes Agent1, Agent2 et Agent3 |
| Données quotidiennes | Pas de doublons, provider autorisé, snapshots archivés |
| Échecs | Rejets et erreurs visibles, aucune valeur inventée |
