#!/usr/bin/env python3
"""Préparer documentation/manifestes d'une release SILLAGE Smart IA locale.

Exécution: py -3.12 prepare_sillage_final_publication.py
Aucun accès réseau, installation, mutation de modèles, appel LLM ni action Git.
N'autorise jamais implicitement la publication de données/modèles.
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
DOCS = ROOT / "docs"
EXAMPLES = ROOT / "examples"
OUT = ROOT / "release_review"


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for part in iter(lambda: f.read(1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()


def write_once(path, content):
    """Never overwrite project member-authored text."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        print("CONSERVÉ :", path.relative_to(ROOT))
        return False
    path.write_text(content.rstrip() + "\n", encoding="utf-8")
    print("CRÉÉ :", path.relative_to(ROOT))
    return True


def json_once(path, data):
    return write_once(path, json.dumps(data, ensure_ascii=False, indent=2))


def relative_path(p):
    try:
        return p.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return "EXTERNAL_PATH_NOT_PORTABLE"


def model_assets():
    try:
        sys.path.insert(0, str(ROOT))
        from agent1_release.settings import Settings, GT_SHA, M2_SHA, V1_SHA, V3_SHA
        cfg = Settings.from_env()
        expected = {"gt": GT_SHA, "m2_model": M2_SHA, "v1": V1_SHA, "v3": V3_SHA}
        if cfg.v2_manifest.is_file():
            info = json.loads(cfg.v2_manifest.read_text(encoding="utf-8-sig"))
            if isinstance(info, dict):
                expected.update({"v2": info.get("selected_model_weights_sha256"),
                                 "v2_logistic": info.get("logistic_baseline_portable_json_sha256")})
        rows = []
        for name, path in cfg.paths().items():
            exists = path.is_file()
            sha = digest(path) if exists else None
            exp = expected.get(name)
            rows.append({
                "artifact": name, "path": relative_path(path),
                "bytes": path.stat().st_size if exists else None,
                "sha256": sha, "expected_sha256": exp,
                "integrity": "MATCH" if exists and exp and sha == exp else
                    "MISMATCH" if exists and exp else "PRESENCE_ONLY" if exists else "MISSING",
                "publication_authorization": "PENDING_REVIEW",
                "delivery_method": "UNDECIDED",
            })
        return rows, None
    except (ImportError, OSError, ValueError, KeyError) as exc:
        return [], str(exc)


def api_metadata():
    try:
        sys.path.insert(0, str(ROOT))
        from sillage_api import app
        spec = app.openapi()
        operations = []
        for path, methods in sorted(spec.get("paths", {}).items()):
            for method, op in methods.items():
                if method.lower() not in {"get", "post", "put", "patch", "delete"}:
                    continue
                if not path.startswith("/v1/"):
                    continue
                rb = op.get("requestBody", {}).get("content", {}).get("application/json", {})
                operations.append({
                    "method": method.upper(), "path": path,
                    "summary": op.get("summary", ""),
                    "request_schema": rb.get("schema", {}),
                    "responses": list(op.get("responses", {}).keys()),
                })
        return operations, None
    except Exception as exc:
        return [], f"{type(exc).__name__}: {exc}"


def publish_registry():
    p = OUT / "PUBLICATION_ASSET_REGISTER.csv"
    if not p.exists():
        return [], "Registre inexistant"
    try:
        with p.open(encoding="utf-8-sig", newline="") as fd:
            rows = list(csv.DictReader(fd))
        return rows, None
    except (OSError, UnicodeError, csv.Error) as exc:
        return [], str(exc)


def main():
    if not (ROOT / "sillage_api.py").is_file() or not (ROOT / "agent1_release/router.py").is_file():
        raise SystemExit("Exécuter depuis sillage-smart-ia avec sillage_api.py et les agents présents.")
    DOCS.mkdir(exist_ok=True)
    EXAMPLES.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    now = datetime.now(timezone.utc).isoformat()
    assets, asset_error = model_assets()
    api, api_error = api_metadata()
    review, registry_error = publish_registry()
    inventory = {"generated_at_utc": now, "release": "LOCAL_CANDIDATE_NOT_PUBLICATION_APPROVED",
                 "agent1_runtime": {"artifacts": assets, "inspection_error": asset_error},
                 "api": {"operations": api, "inspection_error": api_error},
                 "publication_registry": {"n_assets_reviewed": len(review),
                                          "review_pending": sum(r.get("publication_decision") != "APPROVED_PUBLIC" for r in review),
                                          "inspection_error": registry_error}}
    # This one is generated anew; only metadata, no keys or absolute local machine paths.
    (OUT / "RELEASE_SOURCE_OF_TRUTH.json").write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("CRÉÉ : release_review/RELEASE_SOURCE_OF_TRUTH.json")

    diagram = """# Architecture — SILLAGE Smart IA

## Topologie

```text
Export Google Trends / détecteur M1 en amont
      |
      v
Agent 1 : M1 (événements réels) → M2 V4.3 (classification) → M3 (prévisions)
      |                                                 \\
      +------> Orchestrateur /v1/sillage/analyze <---- Agent 2 M4 (GT150 inter-marchés)
                                                       /
                                    Agent 3 M5 (GT, catalogue OFF/CAA, RAG)
      |
      v
/v1/sillage/chat : contexte structuré M1–M5 + Qwen optionnel + gardes factuelles
```

Une **unique application FastAPI** dans `sillage_api.py` monte les trois routeurs,
le routeur d'orchestration et le chat. `/docs` expose Swagger et `/openapi.json`
la définition OpenAPI réelle.

## Composants et frontières

- **Agent 1 :** route `demo/analyze` = 18 cas M1–M3 réels pré-calculés ; route `run` = inférence gelée M2/M3 à partir d'événements M1 réels, si les neuf artefacts sont présents. `agent_v1` est une dépendance runtime de cet agent.
- **Agent 2 / M4 :** premiers signaux par marché, décalages et corrélations descriptives sans preuve de causalité.
- **Agent 3 / M5 :** contexte GT, candidats OFF/CAA non validés métier, documents admissibles, BM25 + ChromaDB, Qwen optionnel et provenance.
- **Orchestrateur :** interroge les trois agents, assemble une synthèse multi-agents. La date d'analyse M1–M4 peut rester 2026-10 tandis que le chat utilise une coupure documentaire plus récente.
- **Chat :** historique fourni par le client ; aucune persistance conversationnelle serveur promise. Réponses contrôlées sur un sous-ensemble des risques factuels ; **aucune validation scientifique exhaustive** de chaque phrase de Qwen.
- **Collecteur :** import et contrôle d'exports amont fournis ; la tâche planifiée n'acquiert pas les données Google Trends toute seule.

## Deux temporalités

`as_of_month` correspond aux sorties historiques des modèles, `knowledge_cutoff_month` limite la disponibilité des documents RAG. Une note produite le 2026-12-02 peut expliquer rétrospectivement les résultats calculés à 2026-10, mais **ne doit jamais être présentée comme une preuve disponible en octobre**.

## Non-causalité et interprétation

Les indices Google Trends sont **relatifs**, pas des volumes de ventes. Les corrélations/décalages M4 ne prouvent pas la diffusion d'une tendance. Les candidats OFF/CAA nécessitent vérification ; les décisions commerciales restent humaines.
"""
    write_once(DOCS / "ARCHITECTURE.md", diagram)

    md_api = ["# Référence API — générée depuis FastAPI", "", "Il s'agit des routes réellement exposées par `sillage_api.app` au moment de génération. Le schéma normatif est `/openapi.json`, l'interface Swagger `/docs`.", "", f"Dernière génération UTC : `{now}`.", "", "| Méthode | Route | Opération | Réponses déclarées |", "|---|---|---|---|"]
    for op in api:
        md_api.append("| `" + op["method"] + "` | `" + op["path"] + "` | " + op["summary"].replace("|", "\\|") + " | " + ", ".join(op["responses"]) + " |")
    if api_error:
        md_api += ["", "**Impossible d'importer l'application dans cet environnement :** `" + api_error + "`. Vérifier les dépendances avant publication."]
    md_api += ["", "## Appels types", "", "`POST /v1/sillage/analyze` : `examples/analyze_pistachio.json`.", "", "`POST /v1/sillage/chat` : `examples/chat_pistachio_with_rag.json`.", "", "Les 18 cas de démo ne sont **pas** des inférences nouvellement recalculées. Pour le runtime gelé, `POST /v1/agent1/run` a besoin d'un événement M1 réel et des artefacts authentifiés.", "", "Les erreurs de droits, de fichiers manquants, de date non autorisée ou d'Ollama absent doivent être traitées côté frontend ; ne pas supposer que HTTP 200 garantit une approbation métier."]
    write_once(DOCS / "API_REFERENCE.md", "\n".join(md_api))

    artifact_lines = ["# Modèles, données et provenance", "", "**Manifeste calculé à partir des fichiers réels à la date de préparation.** Les empreintes vérifiées garantissent l'identité des fichiers, non leur licence de redistribution.", "", "## Neuf ressources de l'inférence gelée Agent 1", "", "| Rôle | Chemin relatif | Intégrité | Taille (Mio) |", "|---|---|---|---:|"]
    for asset in assets:
        mib = f"{asset['bytes'] / 2**20:.2f}" if asset['bytes'] is not None else "—"
        artifact_lines.append(f"| `{asset['artifact']}` | `{asset['path']}` | `{asset['integrity']}` | {mib} |")
    if asset_error:
        artifact_lines.append("\nInspection impossible : `" + asset_error + "`.")
    artifact_lines += ["", "Les SHA-256 réels et attendus sont conservés dans le fichier local `release_review/RELEASE_SOURCE_OF_TRUTH.json`. La publication des poids `.pt`/`.joblib` et des données CSV reste soumise à autorisation explicite. Le fichier `agent1_release/settings.py` décrit les chemins d'exécution par défaut.", "", "## Référentiels", "", "- **GT150** : données de recherche normalisées, bornées par le dernier snapshot vérifié ; elles ne mesurent ni ventes, ni causalité. Le CSV attendu pour le runtime est identifié par empreinte exacte.", "- **OFF** : 65 150 candidats dans le catalogue local audité ; données et droits de republication à vérifier selon les exports utilisés.", "- **CAA** : 11 680 candidats dans le catalogue local audité ; présence dans un registre de déclarations ≠ preuve de vente.", "- **ChromaDB** : base de vecteurs à construire localement à partir d'un corpus admissible ; ne pas publier un index non vérifié.", "- **Note interne pistachio (2026-12-02)** : document dérivé des résultats des agents ; `internal_use_approved` ne signifie pas publication publique autorisée ; aucune validation externe indépendante.", "", "## Reproductibilité", "", "Une installation depuis un clone ne sera complète qu'après soit (1) livraison autorisée des artefacts avec leurs SHA-256, soit (2) une procédure d'acquisition autorisée et vérifiée. Le succès local actuel ne suffit pas à démontrer ce point.", "", "## Traçabilité des autorisations", "", "Les décisions doivent figurer dans `release_review/PUBLICATION_ASSET_REGISTER.csv` **local**, avec preuve de licence/autorisation et mode de livraison. Ne jamais valider `APPROVED_PUBLIC` par défaut."]
    write_once(DOCS / "DATA_SOURCES_AND_RIGHTS.md", "\n".join(artifact_lines))

    write_once(DOCS / "RAG_CHAT_SAFETY.md", """# RAG, Qwen et contrôles d'intégrité

## M5 documentaire

La récupération lexicale BM25 et la recherche vectorielle Chroma avec `nomic-embed-text` via Ollama peuvent être combinées en hybride (RRF). Le RAG filtre les documents selon leur `published_at`, `available_at`, droits et `knowledge_cutoff_month`. La recherche est **sans document admissible** si aucun passage temporellement et juridiquement éligible n'est présent.

Une réponse `RETRIEVAL_ONLY` signifie que le RAG a recherché les documents sans demander une génération à Qwen. Dans le chat, Qwen peut malgré tout utiliser les sorties structurées M1–M4 quand aucun document RAG n'est disponible ; les deux statuts sont indépendants.

## Provenance

Distinguer **passages récupérés**, **documents uniques** et **documents validés indépendamment**. Deux citations de passages issus d'une note interne dérivée ne sont pas deux validations externes. Le lien Google Trends sous-jacent est un `underlying_data_url`, pas l'URL de la note.

## Contrôles de génération

Les contrôles actuels comparent certains noms de pays, dates explicites et identifiants de citations présents dans les passages récupérés ; une erreur détectée peut bloquer la réponse ou déclencher un repli déterministe. Ils ne valident **pas** chaque nombre associé à chaque mois, ni chaque proposition générée.

Dans le chat, `history` est géré par le client ; ne pas exposer l'historique de conversations comme un stockage serveur. Toutes les conclusions restent sujettes à validation humaine.

## Déploiement prudent

L'Ollama local peut être activé avec `SILLAGE_QWEN_PROVIDER=ollama`, `SILLAGE_QWEN_MODEL=qwen3.5:4b` et `SILLAGE_OLLAMA_HOST=http://127.0.0.1:11434`. Ne jamais rendre son service directement public. Vérifier l'authentification de l'API FastAPI centrale (notamment les endpoints `/v1/sillage/*`) avant tout déploiement réseau.
""")

    write_once(DOCS / "AUTOMATION.md", """# Collecte et déclencheur quotidien

- `pipeline_daily/collector.py` importe des exports CSV amont autorisés, contrôle le schéma/la qualité, gère les snapshots et leurs journaux.
- `sillage_collection_job.py` orchestre la tâche locale à partir de `automation/collection_config.json`.
- `automation/install_daily_task.ps1` sert à installer une tâche planifiée Windows. L'horaire effectivement choisi et les droits du compte de service doivent être vérifiés au déploiement.
- **Important :** aucun connecteur automatique d'acquisition directe Google Trends n'est garanti dans cette livraison. Un statut `WAITING_FOR_PROVIDER_EXPORT` ne signifie pas un échec logiciel, mais que l'export attendu n'a pas été fourni.

## Recette minimale

1. Vérifier la configuration et les chemins relatifs sur la machine cible.
2. Fournir un fichier conforme via la procédure d'export autorisée.
3. Lancer l'import en test et vérifier le rapport de contrôle, le nombre de lignes et le SHA-256 du snapshot.
4. Installer la tâche seulement après test manuel et vérifier le dernier code retour Windows Task Scheduler.

Ne jamais prétendre que le collecteur entraîne automatiquement M2/M3 ni qu'il met à jour les poids gelés. Une nouvelle release as-of exige recalcul et qualification.
""")

    write_once(DOCS / "INSTALLATION_ET_DEPLOIEMENT.md", """# Installation et exécution — Windows Git Bash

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
""")

    write_once(DOCS / "RECETTE_ET_LIMITES.md", """# Recette de release et limites

## Tests déjà constatés sur le poste de préparation (02/12/2026)

- Assemblage local : 587 fichiers, vérification SHA-256 de la copie ; 190 ressources demandant revue avant publication.
- Tests unitaires : `PASS` selon l'audit local ; consulter `release_review/ALL_TESTS.log` pour le détail réel.
- Smoke FastAPI : `PASS` selon l'audit local, analyse multi-agents et chat sans Qwen depuis l'assemblage.
- Inférence gelée réelle : `DYNAMIC_FROZEN_INFERENCE` exécutée sur `pistachio`, 5 marchés, `no_refit=true`, empreintes vérifiées. Rapport `release_review/REAL_RUNTIME_E2E.json`.
- Qwen+RAG hybride : test local antérieur sur la note interne pistachio ; 2 passages, 1 document, 0 validation indépendante. Non garanti depuis un clone vierge.

## Commandes de recette locale

```bash
cd ~/Projects/Givaudan/sillage-smart-ia
unset SILLAGE_M5_REQUIRE_VECTOR
export SILLAGE_M5_RETRIEVAL=lexical
py -3.12 -m pytest agent1_release/tests agent2_m4/tests agent3_m5/tests pipeline_daily/tests -q
py -3.12 agent1_release/scripts/preflight.py --strict
py -3.12 scripts/validate_frozen_runtime.py
py -3.12 sillage_smart_release_gate.py
```

## Conditions restant à valider avant publication comme release autonome

1. Retrouvez l'implémentation du détecteur M1 original ; la route Agent1 prouve qu'elle **consomme** des événements M1 authentiques, pas qu'elle exécute la détection M1 elle-même.
2. Choisir et autoriser la redistribution de chaque modèle et jeu de données nécessaire aux consommateurs GitHub.
3. Tester installation **neuve et isolée** depuis les fichiers effectivement versionnés (sans les bases/caches du PC de préparation).
4. Vérifier les gardes de génération au-delà des contrôles ciblés (association valeurs–mois, concordance citation/affirmation).
5. Vérifier l'authentification et la protection des endpoints centraux avant déploiement non local.

Les 18 cas démonstratifs restent distincts de l'inférence gelée réelle. Les résultats statistiques ne prouvent pas de succès de vente.
""")

    write_once(DOCS / "FRONTEND_HANDOFF.md", """# Passation équipe Data / frontend

**Point d'accès local** : `http://127.0.0.1:8000` et schéma exact `/openapi.json`. Ne pas reconstituer le contrat depuis des captures ; générer les types clients depuis le schéma réel si nécessaire.

| Flux | Endpoint | Usage |
|---|---|---|
| Exemples Agent 1 | `GET /v1/agent1/demo/cases` | Découvrir les cas archivés |
| Analyse historique Agent 1 | `POST /v1/agent1/demo/analyze` | Restituer un cas, pas recalculer |
| Inférence gelée Agent 1 | `POST /v1/agent1/run` | Calcul depuis événements M1 autorisés |
| Comparaison marchés | `POST /v1/agent2/analyze` | M4, descriptif, non causal |
| Analyse documentaire | `POST /v1/agent3/report` | M5 avec preuve et provenance |
| Analyse Smart | `POST /v1/sillage/analyze` | Contexte 3 agents |
| Chat Smart | `POST /v1/sillage/chat` | Réponse conditionnelle Qwen |

Exemples dans `examples/`. `use_llm=false` fournit une restitution sans génération. `as_of_month` et `knowledge_cutoff_month` doivent être présentés distinctement dans l'interface. Respecter les statuts de blocage/absence documentaire et ne pas afficher `ANSWER_WITH_CITATIONS` comme validation de chaque affirmation. Exposer `model_forecasts` depuis les données structurées du modèle plutôt que recopier les chiffres du texte Qwen.

Afficher le nombre de **documents uniques**, pas seulement le nombre de passages. Ne pas traiter une note interne comme une validation externe.
""")

    json_once(EXAMPLES / "analyze_pistachio.json", {
        "topic_id": "pistachio", "country_iso2": "FR", "markets": ["FR", "JP"],
        "as_of_month": "2026-10", "question": "Analyse la tendance de la pistache."
    })
    json_once(EXAMPLES / "chat_pistachio_with_rag.json", {
        "topic_id": "pistachio", "country_iso2": "FR", "markets": ["FR", "JP"],
        "as_of_month": "2026-10", "knowledge_cutoff_month": "2026-12",
        "question": "Quelles sont les prévisions M3 et leurs limites documentées ?",
        "history": [], "use_llm": True
    })

    readme = ROOT / "README.md"
    if readme.exists():
        content = readme.read_text(encoding="utf-8")
        marker = "<!-- SILLAGE_PUBLICATION_DOCS_INDEX_V1 -->"
        if marker not in content:
            block = """

<!-- SILLAGE_PUBLICATION_DOCS_INDEX_V1 -->
## Documentation de livraison

- [Architecture multi-agents](docs/ARCHITECTURE.md)
- [Contrat FastAPI / Swagger](docs/API_REFERENCE.md)
- [Passation équipe Data](docs/FRONTEND_HANDOFF.md)
- [Données, modèles et autorisations](docs/DATA_SOURCES_AND_RIGHTS.md)
- [RAG, chat Qwen et limites de sécurité](docs/RAG_CHAT_SAFETY.md)
- [Installation et déploiement](docs/INSTALLATION_ET_DEPLOIEMENT.md)
- [Collecteur et tâche planifiée](docs/AUTOMATION.md)
- [Recette et limites vérifiées](docs/RECETTE_ET_LIMITES.md)

**Statut de publication :** assemblage local testé, mais publication publique conditionnée à la vérification des 190 ressources signalées et à un clone propre reproductible. Les modèles et données ne sont pas automatiquement inclus par Git en raison du `.gitignore` restrictif.
"""
            readme.write_text(content.rstrip() + "\n" + block, encoding="utf-8")
            print("ACTUALISÉ : README.md (sommaire docs)")
        else:
            print("CONSERVÉ : README.md (sommaire déjà présent)")
    else:
        print("ATTENTION : README.md absent")

    approved = [r for r in review if r.get("publication_decision") == "APPROVED_PUBLIC" and
                (r.get("license_or_authorization_evidence") or "").strip()]
    unfinished = len(review) - len(approved)
    missing = [a["artifact"] for a in assets if a["integrity"] in {"MISSING", "MISMATCH"}]
    ignored_critical = [a["artifact"] for a in assets if a["path"].lower().endswith((".csv", ".pt", ".joblib"))]
    note = ["# Plan de publication — pas de push avant revue", "",
            f"Généré le `{now}`.", "", "## État connu", "",
            f"- Artefacts M1–M3 : **{len(assets)}/9** inspectés ; erreurs d'intégrité : `{missing or 'aucune'}`.",
            f"- Contrat OpenAPI : **{len(api)} routes `/v1/`** importées ; erreur : `{api_error or 'aucune'}`.",
            f"- Registre des fichiers à revue : **{len(review)}** ; à valider avec preuve : **{unfinished}**.",
            f"- Fichiers M1–M3 probablement ignorés par les motifs `.gitignore` : `{ignored_critical}`.", "",
            "## Garde de publication", "",
            "- [ ] Associer à chaque ressource publique une licence/autorisation écrite (ne rien approuver automatiquement).",
            "- [ ] Conserver le modèle M2 `.joblib`, les poids M3 et le CSV GT150 exact, ou définir un téléchargement autorisé avec SHA-256 et test reproductible.",
            "- [ ] Vérifier séparément les données à inclure dans les démos archivées (`agent_v1/data/...json`) : elles sont **ignorées** par Git.",
            "- [ ] Définir un corpus RAG public conforme ; exclure les notes `internal_use_approved`.",
            "- [ ] Ne pas ajouter la base locale `agent3_m5/data/catalog.sqlite3` ni le stockage vectoriel généré ; tester la reconstruction depuis données autorisées.",
            "- [ ] Faire un clonage propre, réinstaller et lancer tests, runtime, Swagger, M5 et automatisation.",
            "- [ ] Inspecter l'ensemble des fichiers *staged* avec `git diff --cached --name-status` et `git diff --cached --check`, scanner les secrets.",
            "- [ ] Pousser uniquement après gates et revue humaine ; la réussite locale seule ne suffit pas.", "",
            "## Prochaine action", "",
            "Décider la livraison des artefacts de runtime à partir du registre local : les fichiers `.csv`, `.joblib`, `.pt` sont ignorés par défaut et ne seront pas inclus dans `git add -A`. Ne jamais faire `git add -f` sur tout le dossier de données."]
    (OUT / "PUBLICATION_PLAN.md").write_text("\n".join(note) + "\n", encoding="utf-8")
    print("CRÉÉ : release_review/PUBLICATION_PLAN.md")
    print("\n=== SYNTHÈSE ===")
    print("Modèles / artefacts inventoriés :", len(assets), "| intégrité incorrecte :", missing)
    print("Routes OpenAPI :", len(api), "| erreur :", api_error)
    print("Ressources en revue :", len(review), "| non autorisées pour publication :", unfinished)
    print("Aucune action Git effectuée. Aucun fichier de données/modèle publié.")
    if asset_error or api_error or missing:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
