# SILLAGE Smart IA — Givaudan Hackathon 2026

> **Livraison technique du groupe 22 : 3 agents, 5 modules M1–M5, une seule API FastAPI et un seul Swagger.**

SILLAGE étudie l'émergence et l'évolution de concepts alimentaires à partir d'indices de recherche, compare les chronologies entre marchés et fournit un contexte documentaire contrôlé. Il ne prédit **ni les ventes ni le succès commercial** et ne prend aucune décision métier automatiquement.

## Architecture

```text
                  API UNIQUE : sillage_api:app
                  Swagger : http://127.0.0.1:8000/docs
                                |
           +--------------------+--------------------+
           |                    |                    |
      Agent 1                 Agent 2                Agent 3
     M1/M2/M3                   M4                     M5
 détection / classe       comparaison pays      GT/OFF/CAA + RAG
   / prévisions             et décalages         BM25 + Chroma + Qwen
           +--------------------+--------------------+
                                |
               /v1/sillage/analyze
               /v1/sillage/chat

Collecte : pipeline_daily + automation Windows (indépendant du serveur)
```

Les routes `v1/agent1`, `v1/agent2`, `v1/agent3` sont des **routeurs de la même application FastAPI**, pas trois microservices ni trois Swagger distincts.

## Installation locale (Windows Git Bash, Python 3.12)

```bash
cd ~/Projects/Givaudan/sillage-smart-ia
py -3.12 -m venv .venv
source .venv/Scripts/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-release.txt
```

Les **données et poids nécessaires au runtime** ne sont pas tous inclus automatiquement dans le dépôt Git public. Suivre [`docs/ASSETS_ET_REPRODUCTIBILITE.md`](docs/ASSETS_ET_REPRODUCTIBILITE.md) pour restaurer le paquet local autorisé, puis vérifier les SHA-256. Ne pas traiter une installation de code seule comme une preuve d'inférence complète.

## Démarrer l'unique API

```bash
export SILLAGE_QWEN_PROVIDER=disabled
export SILLAGE_M5_RETRIEVAL=lexical
python -m uvicorn sillage_api:app --host 127.0.0.1 --port 8000
```

Ouvrir **http://127.0.0.1:8000/docs** (si le port est occupé, utiliser `--port 8001` puis `/docs`).

**Analyser les trois agents** — `POST /v1/sillage/analyze` :

```json
{
  "topic_id": "pistachio", "country_iso2": "FR",
  "markets": ["FR", "JP"], "as_of_month": "2026-10",
  "question": "Analyse la pistache et les marchés précurseurs."
}
```

**Chat contextuel** — `POST /v1/sillage/chat` :

```json
{
  "topic_id": "pistachio", "country_iso2": "FR",
  "markets": ["FR", "JP"], "as_of_month": "2026-10",
  "knowledge_cutoff_month": "2026-12",
  "question": "Explique les prévisions et leurs limites.",
  "history": [], "use_llm": false
}
```

Pour le chat génératif local, installer Ollama et les modèles requis ; configurer `SILLAGE_QWEN_PROVIDER=ollama`, `SILLAGE_QWEN_MODEL=qwen3.5:4b` et `SILLAGE_M5_RETRIEVAL=hybrid` après avoir construit Chroma. Le chat peut être plus lent sur CPU ; le modèle n'est **pas téléchargé** par `pip` ni versionné dans Git.

## Deux modes distincts de l'Agent 1

- **Démonstration** `/v1/agent1/demo/analyze` : restitution de **18 cas réels pré-calculés**, photographie historique 2026-10.
- **Inférence gelée** `/v1/agent1/run` : consommation des **événements réels M1** puis inférence M2/M3 gelée. Le test réel *pistachio* a renvoyé 5 résultats, `DYNAMIC_FROZEN_INFERENCE`, `no_refit=true`, modèles de SHA conformes. Cela ne teste **pas** à nouveau le détecteur M1 lui-même.

## Statut de la collecte et limites scientifiques

Le déclencheur Windows planifie le **traitement d'exports autorisés**, pas une acquisition automatique Google Trends vérifiée. Le catalogue OFF/CAA comporte 65 150 + 11 680 **candidats à examiner**, pas des preuves indépendantes de vente. Les indices Google Trends sont relatifs, normalisés selon les périmètres, et les décalages M4 ne prouvent aucune causalité. Le RAG historique exclut les documents postérieurs à la date limite ; la note pistache créée le 02/12/2026 est **interne dérivée** et non une confirmation indépendante.

## Tests et recette

```bash
python -m pytest agent1_release/tests agent2_m4/tests agent3_m5/tests -q
python agent1_release/scripts/preflight.py --strict
python finaliser_sillage_smart_ia.py --verify
```

Le préflight strict nécessite les fichiers GT150 et poids gelés. Les tests de performance et de relecture métier doivent être effectués séparément. Voir les [preuves de recette](docs/RECETTE_ET_LIMITES.md).

## Guides

- [Guide d'installation](docs/INSTALLATION_ET_DEPLOIEMENT.md)
- [Contrat API et Swagger](docs/API_REFERENCE.md)
- [Architecture détaillée](docs/ARCHITECTURE.md)
- [RAG, citations et Qwen](docs/RAG_CHAT_SAFETY.md)
- [Données, modèles et droits](docs/DATA_SOURCES_AND_RIGHTS.md)
- [Artefacts et reproductibilité](docs/ASSETS_ET_REPRODUCTIBILITE.md)
- [Déclencheur/collecte](docs/AUTOMATION.md)
- [Passation à l'équipe Data](docs/FRONTEND_HANDOFF.md)
- [Checklist de publication](docs/RELEASE_PUBLISH_CHECKLIST.md)

**Responsabilité :** toute décision commerciale reste humaine ; le dépôt public ne doit contenir ni secrets, ni document `internal_use_approved` non destiné à publication, ni corpus confidentiel.
