# Contrat des routes réellement exposées par FastAPI

Toutes les routes ci-dessous appartiennent à **une seule** application `sillage_api:app`.

| Méthode | Route | Description Swagger |
|---|---|---|
| `POST` | `/v1/agent1/demo/analyze` | Demo Analyze |
| `GET` | `/v1/agent1/demo/cases` | Demo Cases |
| `GET` | `/v1/agent1/health` | Health |
| `POST` | `/v1/agent1/run` | Run Full Agent |
| `POST` | `/v1/agent2/analyze` | Analyze |
| `GET` | `/v1/agent2/health` | Health |
| `GET` | `/v1/agent3/candidates/{topic_id}` | Candidate Evidence |
| `GET` | `/v1/agent3/catalog/{topic_id}` | Catalog |
| `GET` | `/v1/agent3/health` | Health |
| `POST` | `/v1/agent3/report` | Report |
| `GET` | `/v1/agent3/trends/{topic_id}` | Trends Context |
| `POST` | `/v1/sillage/analyze` | Analyze (sans `as_of_month` : mois du dernier cycle automatique) |
| `GET` | `/v1/sillage/latest` | Dernier cycle automatique calculé |
| `POST` | `/v1/sillage/chat` | Chat |

Swagger interactif : `/docs` ; schéma : `/openapi.json`.
Les chemins des routeurs agents ne sont pas des serveurs distincts.
