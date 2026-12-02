# SILLAGE — Agent 1 complet : M1 → M2 → M3

**Version :** `1.0.0-hackathon` — 2 décembre 2026
**Portée :** un agent d'analyse prédictive utilisant **M1 (événements détectés) → M2 V4.3 (classification) → M3 V1/V2/V3/V3.1 (prévisions et décision prudente)**.
**Architecture :** **un seul serveur FastAPI pour les trois agents de SILLAGE**. Ce dossier livre le routeur de l'Agent 1, **pas** trois API distinctes.

## Sommaire de la livraison

- `router.py` : **APIRouter** de l'Agent 1, montable directement dans l'API centrale.
- `m1_input.py` : validation stricte des événements M1 réels, interdiction du synthétique, restriction `as-of`.
- `models_runtime.py` : orchestration effective M1 → M2 → M3, sans réentraînement et avec contrôle SHA-256.
- `settings.py` : chemins de GT150, des poids gelés et paramètres de sécurité.
- `central_api_example.py` : exemple d'une **seule** application FastAPI (à remplacer par l'API centrale réelle).
- `scripts/preflight.py` : vérification des dépendances gelées avant déploiement.
- `tests/` : tests du contrat, de la sécurité, des cas réels et des refus attendus.
- `deploy/` : Dockerfile, Compose, indications `.dockerignore`.
- `docs/` : contrat technique, procédure d'exploitation, limites et rapport PDF + LaTeX.
- Le dossier `agent_v1/` existant reste la bibliothèque de **restitution/documentation**, sans démarrer sa propre instance FastAPI en production.

## Démarrage rapide — Windows Git Bash, racine de `sillage-ia`

```bash
py -3.12 -m pip install -r agent1_release/requirements.txt
py -3.12 -m pytest agent1_release/tests/test_agent1_api.py -q
py -3.12 agent1_release/scripts/preflight.py --strict
py -3.12 -m uvicorn agent1_release.central_api_example:app --host 127.0.0.1 --port 8000
```

**Le préflight strict DOIT être au vert pour l'inférence dynamique.** Les poids M3 ont été archivés dans `M3/release_final_20261202/frozen_models/`; il faut aussi retrouver **le vrai `modele_v43.joblib` M2 gelé** et **le fichier maître GT150** sur le PC de l'équipe. Ne pas remplacer un fichier manquant par un modèle réentraîné ou un CSV reconstruit.

Pour accéder à la documentation locale de l'unique API d'exemple : <http://127.0.0.1:8000/docs>. L'API du reste de l'équipe peut exposer ses propres docs à un autre chemin.

### Appels

**Cas de démonstration déjà calculé** :

```bash
curl -s -X POST http://127.0.0.1:8000/v1/agent1/demo/analyze \
-H 'Content-Type: application/json' \
-d '{"topic_id":"matcha","country_iso2":"FR","as_of_month":"2026-10","use_llm":false}'
```

**Exécution complète depuis les détections M1 réellement exportées** :

```bash
curl -s -X POST http://127.0.0.1:8000/v1/agent1/run \
-H 'Content-Type: application/json' \
-d '{"as_of_month":"2026-10","question":"Analyse les signaux alimentaires","use_llm":false}'
```

L'endpoint `/run` charge les **signaux de M1**, calcule une **nouvelle inférence M2 gelée** sur GT150, puis exécute **CNN V1 + CNN V2/logistique + M3 V3**, applique **V3.1** et renvoie la synthèse exploitable. Cette route n'est **pas** une lecture de 18 JSON pré-calculés. Elle nécessite les vrais artefacts locaux.

On peut également fournir `m1_events` dans la requête ; les enregistrements doivent être **des sorties réelles** du détecteur M1, avec `ingredient`, `country`, `date`, `source=google_trends_*`, `is_new_emergence=true` et `is_synthetic=false`. **Ce routeur ne remplace pas l'algorithme de détection M1 déjà développé par l'équipe** : il en consomme les résultats.

## Intégration dans l'unique FastAPI de l'équipe

Dans le fichier contenant **l'unique** `app=FastAPI()` :

```python
from agent1_release.router import router as agent1_router
app.include_router(agent1_router)
```

Les agents 2 et 3 sont ajoutés de la même façon **par l'équipe technique**. Le chemin Agent 1 commence par `/v1/agent1/`, sans collision avec les routes des autres agents. **Ne pas lancer trois processus d'API pour les trois agents**. La démo autonome est seulement une facilité de développement.

## Contrôle de provenance

- `GT150` fichier maître : SHA-256 attendu `c52ad6010a4854543a217005af00c1e66829b7e5e776245da76e1fa97d751c13`.
- `M2 V4.3` modèle : SHA-256 attendu `5332338396a67789fabc31125d547060b19f403976eb40aae96f277f85653f04`.
- `CNN V1` : SHA-256 attendu `bd9a366d7c7d7019b5d0ee25ba5e7071c0cddb649badc20684b9efd03e4bcf62`.
- `M3 V3` : SHA-256 attendu `fd195c540c5f88b601f6e1989f141fb046b6952ba7f04eae9113a1de5e4dbdd9`.
- V2 est également vérifié par son **manifeste original**, avant chargement des poids et de la logistique portable.

**Le modèle M3 est gelé et son TEST23 a été consommé une seule fois.** Le TEST23 mesurait la **persistance d'un indice de recherche**, pas le succès commercial. Le CNN V1 a une MAE inférieure aux baselines sur 3 horizons; la précision des alertes d'essoufflement V3 est **63,75 %**, inférieure à l'objectif fixé. Toutes les alertes d'essoufflement restent des **hypothèses à vérifier humainement**.

## Modes clairement distincts

| Mode | Endpoint | Ce qui s'exécute | Pré-requis |
|---|---|---|---|
| `demo` | `POST /v1/agent1/demo/analyze` | Restitution de **18 cas M1/M2/M3 réels déjà calculés** | `agent_v1/data/...json` |
| `runtime` | `POST /v1/agent1/run` | M1 événements → **M2 inférence** → **M3 V1/V2/V3** → V3.1 → synthèse | GT150 + M2 `.joblib` + modèles M3 + exports M1 |

Le modèle n'est **pas** alimenté par des données live au-delà d'octobre 2026 : une collecte plus récente exige une **nouvelle version des données** et une vérification `as-of`.

## Déploiement & sécurité

En production, définir `SILLAGE_ENV=production` et une clé `SILLAGE_AGENT1_API_KEY` dans l'environnement du serveur (jamais dans Git). L'API exige alors l'en-tête `X-Sillage-Api-Key`. L'API centrale doit également gérer HTTPS, politique d'authentification, limites de débit, accès aux logs et secrets.

Le moteur RAG permet de récupérer des **sources OFF/CAA existantes** si elles sont ingérées par l'équipe dans `agent_v1/data/document_sources.jsonl` avec URL/date/passages. Aucun document n'est inventé ; s'il n'y en a pas, la restitution reste déterministe. Le LLM est optionnel, désactivé sans documents et non requis pour la livraison statistique de l'Agent 1.

## Limites de validation technique

Les tests automatisés du package valident l'API, la sécurité, la conformité M1 et les 18 résultats archivés. **Le chemin complet depuis les modèles gelés n'a pas pu être rejoué dans l'environnement de construction**, faute du `.joblib` M2 original et du maître GT150 complet. **Le préflight et le test `/run` sur le PC de l'équipe sont donc des prérequis effectifs à l'annonce « déployé de bout en bout ».** Un paquet correctement construit et une démo réussie ne sont pas à eux seuls cette preuve.

Voir `docs/CONTRAT_TECHNIQUE.md`, `docs/CHECKLIST_DEPLOIEMENT.md` et `docs/RAPPORT_LIVRAISON_AGENT1.pdf`.
