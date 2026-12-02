# Référence API — générée depuis FastAPI

Il s'agit des routes réellement exposées par `sillage_api.app` au moment de génération. Le schéma normatif est `/openapi.json`, l'interface Swagger `/docs`.

Dernière génération UTC : `2026-12-02T22:14:10.062156+00:00`.

| Méthode | Route | Opération | Réponses déclarées |
|---|---|---|---|
| `POST` | `/v1/agent1/demo/analyze` | Demo Analyze | 200, 422 |
| `GET` | `/v1/agent1/demo/cases` | Demo Cases | 200, 422 |
| `GET` | `/v1/agent1/health` | Health | 200 |
| `POST` | `/v1/agent1/run` | Run Full Agent | 200, 422 |
| `POST` | `/v1/agent2/analyze` | Analyze | 200, 422 |
| `GET` | `/v1/agent2/health` | Health | 200 |
| `GET` | `/v1/agent3/candidates/{topic_id}` | Candidate Evidence | 200, 422 |
| `GET` | `/v1/agent3/catalog/{topic_id}` | Catalog | 200, 422 |
| `GET` | `/v1/agent3/health` | Health | 200 |
| `POST` | `/v1/agent3/report` | Report | 200, 422 |
| `GET` | `/v1/agent3/trends/{topic_id}` | Trends Context | 200, 422 |
| `POST` | `/v1/sillage/analyze` | Analyze | 200, 422 |
| `POST` | `/v1/sillage/chat` | Chat | 200, 422 |

## Appels types

`POST /v1/sillage/analyze` : `examples/analyze_pistachio.json`.

`POST /v1/sillage/chat` : `examples/chat_pistachio_with_rag.json`.

Les 18 cas de démo ne sont **pas** des inférences nouvellement recalculées. Pour le runtime gelé, `POST /v1/agent1/run` a besoin d'un événement M1 réel et des artefacts authentifiés.

Les erreurs de droits, de fichiers manquants, de date non autorisée ou d'Ollama absent doivent être traitées côté frontend ; ne pas supposer que HTTP 200 garantit une approbation métier.
