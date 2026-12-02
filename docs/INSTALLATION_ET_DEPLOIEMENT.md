# Installation et exécution — Windows Git Bash

## Prérequis

Python 3.12, Git, accès aux artefacts et exports autorisés, Ollama pour la génération Qwen et les embeddings, environnement dédié avec dépendances des trois agents. Les versions exactes des dépendances restent à confirmer par une installation sur une machine neuve.

```bash
cd ~/Projects/Givaudan/sillage-smart-ia
py -3.12 -m venv .venv
source .venv/Scripts/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Démo déterministe sans moteur vectoriel

```bash
export SILLAGE_QWEN_PROVIDER=disabled
export SILLAGE_M5_RETRIEVAL=lexical
unset SILLAGE_M5_REQUIRE_VECTOR
python -m uvicorn sillage_api:app --host 127.0.0.1 --port 8000
```

Consulter `http://127.0.0.1:8000/docs` et `http://127.0.0.1:8000/openapi.json`.

## Mode RAG hybride + Qwen

```bash
ollama pull qwen3.5:4b
ollama pull nomic-embed-text
export SILLAGE_QWEN_PROVIDER=ollama
export SILLAGE_QWEN_MODEL=qwen3.5:4b
export SILLAGE_M5_RETRIEVAL=hybrid
export SILLAGE_M5_REQUIRE_VECTOR=true
```

Construire au préalable un corpus et l'index Chroma selon `agent3_m5/README.md` et les conditions de droits. Un simple `ollama pull` ne construit pas le corpus.

## Sécurité

`.env.example` ne contient aucun secret ; les clés sont définies uniquement via l'environnement. Les tests locaux ne constituent pas une recette de sécurité de production. Vérifier clés API, restrictions d'accès, journalisation, limitation de débit et HTTPS avant de servir un réseau partagé.

## Dépannage

- `503` / fichiers absents : vérifier les 9 artefacts gelés, leurs chemins et SHA-256.
- `NO_VERIFIABLE_DOCUMENT` : vérifier la coupure documentaire et les dates de disponibilité ; ce n'est pas nécessairement une absence de données M1–M4.
- Qwen indisponible : vérifier Ollama local, le modèle et les variables `SILLAGE_*`.
- Chroma non disponible : vérifier que l'index a été construit ; ne pas prétendre avoir testé l'hybride si on n'utilise que le lexical.
