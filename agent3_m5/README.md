# Agent 3 SILLAGE — M5 RAG documentaire + Qwen 3.5

**État :** code M5 RAG / ingestion / retrieval hybride testé sur cas unitaires, **aucun corpus OFF/CAA réel livré dans ce ZIP et aucun appel Qwen/Chroma réel effectué ici**. L'index et les API keys sont exclus de Git. Voir `../README_DEMARRER_ICI.md` pour le plan global.

## Principes

- Le module exporte **uniquement** `router: APIRouter`; l'équipe Tech le monte dans **la seule FastAPI du projet**.
- L'indexation accepte JSONL et CSV canoniques; PDF, TXT et Markdown locaux avec `.meta.json` de provenance. Pas de scraping. PDF scannés sans texte : refus (pas d'OCR implicite).
- Vérifie `published_at`, `available_at`, URL et statut des droits avant indexation. La récupération peut appliquer une date de coupure `as_of_month` stricte.
- Retrieval lexical BM25 + index vectoriel ChromaDB local avec embeddings Ollama; fusion RRF hybride; régression lexicale explicite si le vecteur est indisponible.
- Qwen3.5 (local Ollama 9B/4B OU Model Studio hébergé) reçoit des passages documentaires sélectionnés et des sorties ML. L'API rejette les citations à des IDs inconnus et refuse de générer en absence de documents.
- Les sorties Agent1/Agent2 envoyées au serveur doivent venir de l'orchestrateur interne, **pas d'un utilisateur externe**.

## Installation sur Windows / Git Bash

```bash
cd ~/Projects/Givaudan/sillage-ia
py -3.12 -m pip install -r agent3_m5/requirements.txt
py -3.12 -m pytest agent3_m5/tests -q
```

## Insérer les documents réels (sous réserve de droits)

Placer dans `agent3_m5/data/raw/` des CSV ou JSONL canoniques, chaque ligne contenant `doc_id,title,published_at,available_at,source_url,rights_status,source_type,content` plus `topic_ids`, `markets` si disponibles. Voir `examples/DOCUMENT_SCHEMA_REEL.json` (placeholder **NON UTILISABLE** comme contenu réel). Les documents PDF doivent avoir un fichier adjacent `nom.pdf.meta.json` avec les métadonnées. **Ne pas ajouter les fichiers de données à Git.**

```bash
py -3.12 -m agent3_m5.ingest --input agent3_m5/data/raw --out agent3_m5/data/index.jsonl
```

Contrôler le fichier généré `agent3_m5/data/index.manifest.json` : `n_chunks > 0`, `errors` vide, vrais droits approuvés. Les champs `source_url` et dates sont fournis par le collecteur; une URL bien formée n'est pas vérifiée en ligne.

## Qwen3.5 local avec Ollama

Après installation Ollama et téléchargement des poids :

```bash
ollama pull qwen3.5:4b
export SILLAGE_QWEN_PROVIDER=ollama
export SILLAGE_QWEN_MODEL=qwen3.5:4b
export SILLAGE_QWEN_BASE_URL=http://127.0.0.1:11434/v1
export SILLAGE_QWEN_API_KEY=ollama
```

La version 4B reste à tester sur la machine de l'équipe (mémoire et latence). Ne pas la remplacer sans reporter le changement de modèle.

## Alternative Qwen hébergé

```bash
export SILLAGE_QWEN_PROVIDER=modelstudio
export SILLAGE_QWEN_MODEL=qwen3.5-flash
export SILLAGE_QWEN_BASE_URL='URL_HTTPS_CONSOLE_MODEL_STUDIO'
export SILLAGE_QWEN_API_KEY='CLE_NON_PUBLIEE'
# Après validation de la politique de transfert de données :
export SILLAGE_ALLOW_EXTERNAL_DOCUMENTS=true
```

La clé, les documents et les extraits potentiellement privés ne doivent jamais être publiés. Le SDK `openai` est un client d'API **compatible**, pas le modèle utilisé.

## Contrat API

`GET /v1/agent3/health` : disponibilité de l'index.
`POST /v1/agent3/report` : recherche documentaire et synthèse Qwen optionnelle.
Entrée : `examples/report_request.json` (retour `NO_VERIFIABLE_DOCUMENT` si index vide).
Sorties : `status`, `retrieved_evidence`, `citations`, `answer`, `limitations`, plus contexte de provenance.

Dans la FastAPI unique :

```python
from agent3_m5.router import router as agent3_router
app.include_router(agent3_router)
```

L'exemple local `equipe_tech/api_unique_example.py` monte Agent1 et Agent3 sur **le même** objet FastAPI; ajouter Agent2 après sa livraison. Ce fichier est une démonstration, pas un déploiement des trois agents.

## Sécurité et limites

- `SILLAGE_ENV=production` exige `SILLAGE_SHARED_API_KEY` pour protéger `/report`; renforcer au niveau de la gateway commune (HTTPS, rate limiting, auth).
- Ne pas exposer les URL de documents ou index non autorisés; appliquer la politique de droits. La transmission Model Studio est désactivée par défaut.
- Le retrieval lexical et les réponses Qwen nécessitent une **évaluation métier sur vrais documents**. Les tests unitaires avec documents clairement fictifs de test ne constituent ni un corpus RAG ni une preuve de performance.
- Pas de décision commerciale automatique; M3 ne prédit que l'intérêt relatif sur six mois, et les alertes d'essoufflement sont incertaines.
- Les citations validées par ID garantissent seulement que le passage existe dans l'index, **pas que chaque affirmation du LLM est étayée** : vérification humaine indispensable pour la livraison métier.


## Complément final - ChromaDB + embeddings locaux

Installer le backend vectoriel dans l'environnement commun :

```bash
py -3.12 -m pip install -r agent3_m5/requirements-vector.txt
ollama pull nomic-embed-text
ollama pull qwen3.5:4b
py -3.12 -m agent3_m5.ingest --input agent3_m5/data/raw --out agent3_m5/data/index.jsonl
py -3.12 -m agent3_m5.build_vectors --index agent3_m5/data/index.jsonl
```

La 3e commande **échoue explicitement si l'index documentaire est vide**. Elle ne crée aucune source fictive. Les fichiers d'index restent privés et ignorés par Git.

Configurer Git Bash :

```bash
export SILLAGE_QWEN_PROVIDER=ollama
export SILLAGE_QWEN_MODEL=qwen3.5:4b
export SILLAGE_QWEN_BASE_URL=http://127.0.0.1:11434/v1
export SILLAGE_EMBED_MODEL=nomic-embed-text
export SILLAGE_M5_RETRIEVAL=hybrid
export SILLAGE_M5_REQUIRE_VECTOR=true
```

`SILLAGE_M5_REQUIRE_VECTOR=true` fait refuser la requête si l'index Chroma/Ollama est absent ; ne laisse pas croire qu'un retrieval lexical est un retrieval vectoriel. Dans `hybrid` sans obligation, le résultat signale explicitement `HYBRID_VECTOR_UNAVAILABLE_LEXICAL_FALLBACK`.

L'index Chroma est lié au SHA-256 du JSONL et au nom du modèle d'embedding. Après chaque réingestion, reconstruire l'index vectoriel : l'ancien est considéré périmé. Les filtres de date, de droit, de topic et de marchés sont appliqués **avant** la comparaison vectorielle.

### Vérifier avec l'API commune

```bash
py -3.12 -m pytest agent3_m5/tests pipeline_daily/tests -q
py -3.12 -m uvicorn equipe_tech.api_unique_example:app --host 127.0.0.1 --port 8000
```

`POST /v1/agent3/report`, JSON de `agent3_m5/examples/report_request.json` (remplacer les champs par de vrais concepts et la date correspondante). Le verdict du LLM n'est pas une validation métier. Les citations sont vérifiées par identifiant de passage ; leur exactitude sémantique complète reste à auditer par humains.
