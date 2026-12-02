# SILLAGE - Premier agent d'aide a la decision (prototype versionne)

**Objet.** Orchestrer des sorties *existantes et tracables* de M1 / M2 V4.3 / M3 V3.1,
recuperer de vrais passages documentaires dates, puis produire un avis explicable.
**Le model ne prend jamais la decision commerciale.** Les scores V3 ne sont pas des probabilites calibrees.

## Portee actuelle

- 18 cas **reels** issus de l'inference historique octobre 2026 (4 concepts, 5 marches selon couverture).
- Contrat V3.1: une conclusion principale, historique V1/V2/V3, alertes et provenance.
- RAG documentaire **fonctionnel seulement si des documents fiables sont charges** dans
  `data/document_sources.jsonl`. Sans documents, l'agent le dit explicitement.
- Synthese LLM **optionnelle** via `OPENAI_API_KEY` (non verifiee en ligne dans ce pack).
- Le modele M1/M2/M3 n'est **pas reentraine ni recalcule** a chaque requete ; le mode
  `from-pipeline` est le point d'entree pour brancher un orchestrateur de production.
- Le TEST23 est uniquement dans l'archive scientifique M3 ; jamais utilise comme exemple d'agent.

## Demarrage (depuis la racine `sillage-ia`)

```bash
py -3.12 -m pip install -r agent_v1/requirements.txt
py -3.12 -m pytest agent_v1/tests -q
py -3.12 -m uvicorn agent_v1.main:app --host 127.0.0.1 --port 8013
```

Documentation interactive: `http://127.0.0.1:8013/docs`

```bash
curl -s http://127.0.0.1:8013/health
curl -s -X POST http://127.0.0.1:8013/v1/agent/analyze \
  -H 'Content-Type: application/json' \
  -d '{"topic_id":"matcha","country_iso2":"FR","question":"Que prevoit M3 ?"}'
```

## Ajouter les documents reels OFF / CAA

Ajouter *une ligne JSON par document ou passage* dans `data/document_sources.jsonl`.
Utiliser la forme de `DOC_SCHEMA_EXEMPLE.json`, avec une vraie source et un extrait verifie.
Champs requis: `doc_id`, `title`, `published_at` (YYYY-MM-DD), `source_url`, `content`.
Champs optionnels: `topic_ids` et `markets`. Les URLs sont verifiees **syntaxiquement**, pas par acces reseau.
L'index rejette les dates posterieures
au mois de simulation, les URLs non HTTP(S) et les identifiants en doublon.
Ne pas renseigner de documents fictifs ; respecter les droits de republication.

## Endpoints

| Methode | Endpoint | Role |
|---|---|---|
| GET | `/health` | Validation chargement et nombre de documents |
| GET | `/v1/concepts` | Cas reels disponibles |
| POST | `/v1/agent/analyze` | Avis M1/M2/M3 + retrieval documentaire |
| POST | `/v1/agent/from-pipeline` | Adapter un payload conforme V3.1 du pipeline vivant |

## Points a terminer avant le mot « production »

1. Charger les vrais corpus OFF/CAA avec droits de reutilisation, metadonnees et sources.
2. Verifier M1 et M2 dans le flux vivant, et signer les payloads d'entree.
3. Evaluer le retrieval (precision des citations, pertinence temporelle, couverture) et
   l'option LLM par des experts sur des questions jamais vues.
4. Ajouter authentification API, journalisation, securite, controle d'acces et surveillance.
5. Validation prospective Google Trends: le backtest est retrospective-normalise.

**TEST23 M3**: 4/5 criteres, la precision fade (63.75%) a echoue au critere de 80%.
Ne jamais suggerer l'abandon automatique d'un concept sur cette alerte.
