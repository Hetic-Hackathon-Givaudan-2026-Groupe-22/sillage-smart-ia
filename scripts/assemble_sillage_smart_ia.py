#!/usr/bin/env python3
"""Assemble SILLAGE Smart IA from the LOCAL working tree, without Git actions.

Usage (Windows Git Bash, executed from sillage-ia):
    py -3.12 assemble_sillage_smart_ia.py

Creates ../sillage-smart-ia without touching original source files.
Copies runtime assets locally, but configures Git to ignore assets pending review.
Never creates a Git commit, remote, repository or push.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

CORE_ROOT_FILES = (
    'sillage_api.py',
    'sillage_orchestrator.py',
    'sillage_cross_summary.py',
    'sillage_chat.py',
    'sillage_chat_guard.py',
    'sillage_chat_citations.py',
    'sillage_collection_job.py',
)
CORE_DIRS = (
    'agent1_release',
    'agent_v1',  # REQUIRED: agent1_release.router imports agent_v1.core and agent_v1.llm
    'agent2_m4',
    'agent3_m5',
    'M2',
    'M3',
    'pipeline_daily',
    'automation',
)
OPTIONAL_DIRS = ('M1', 'docs', 'tests', 'scripts', 'equipe_tech', 'models', 'data')
OPTIONAL_ROOT_FILES = (
    'test_m5_pipeline_reel.py',
    'test_m5_ollama_reel.py',
    'pyproject.toml',
    'pytest.ini',
    'setup.cfg',
    'requirements.txt',
    'requirements-dev.txt',
    'Dockerfile',
)
EXCLUDED_DIR_NAMES = {
    '.git', '.venv', 'venv', '__pycache__', '.pytest_cache', '.mypy_cache',
    '.ruff_cache', '.tox', '.idea', '.vscode', '.ipynb_checkpoints',
    'node_modules', 'dist', 'build', '.next', '.gradle',
}
EXCLUDED_FILENAMES = {
    '.env', '.env.local', '.env.production', '.env.development',
    '.DS_Store', 'Thumbs.db', 'credentials.json', 'service-account.json',
    'service_account.json', 'secrets.json', 'token.json', 'id_rsa',
    'id_ed25519', 'known_hosts', 'desktop.ini',
}
EXCLUDED_SUFFIXES = {'.pyc', '.pyo', '.zip', '.7z', '.rar', '.tar', '.gz', '.tmp', '.bak', '.log', '.pem', '.key', '.p12', '.pfx'}
EXCLUDED_SUFFIX_EXACT = ('.sqlite3-shm', '.sqlite3-wal', '.db-shm', '.db-wal')
FLAG_DATA_EXTS = {'.csv', '.jsonl', '.parquet', '.feather', '.xlsx', '.sqlite3', '.db', '.tsv'}
FLAG_MODEL_EXTS = {'.joblib', '.pkl', '.pickle', '.onnx', '.pt', '.pth', '.h5', '.keras', '.safetensors', '.cbm', '.bin', '.npz', '.npy'}
FLAG_LARGE_BYTES = 48 * 1024 * 1024

GITIGNORE = r'''# Python and local environment
__pycache__/
.pytest_cache/
.mypy_cache/
.ruff_cache/
.venv/
venv/
*.pyc
*.pyo
.env
.env.*
!.env.example
*.pem
*.key
*.p12
*.pfx

# Generated databases, logs and local working state
**/*.sqlite3
**/*.sqlite3-*
**/*.db
**/chroma_db/
**/logs/
**/last_run.json
**/last_collection.json
**/data/raw/
**/data/staging/
**/data/off_split/
**/data/inbox/
**/data/archive/
**/data/index.jsonl
**/data/vector_manifest.json
agent3_m5/data/
agent_v1/data/
M2/data/
M3/data/
M3/release_final_20261202/frozen_models/
*.pdf
**/*.manifest.json
*.bak
*.tmp
*.zip
*.7z
*.rar

# Publication gate: validate redistribution before selectively force-adding
# required datasets or model weights. These files ARE copied locally.
*.csv
*.tsv
*.jsonl
*.parquet
*.feather
*.xlsx
*.joblib
*.pkl
*.pickle
*.onnx
*.pt
*.pth
*.h5
*.keras
*.safetensors
*.cbm
*.bin
*.npz
*.npy

# Assembly verification inventory contains local file names and paths
release_review/
'''

README = '''# SILLAGE Smart IA — backend multi-agents (M1 → M5)

**Assemblage local préparatoire** : ce dossier n'est pas encore une release publique vérifiée.

## Modules

- **Agent 1 / M1–M3** : détection, classification M2, prévisions M3. Les endpoints `demo` présentent 18 cas réels **pré-calculés**. `POST /v1/agent1/run` propose un chemin d'inférence gelée à vérifier avec les artefacts et entrées M1 requis.
- **Agent 2 / M4** : premiers signaux confirmés, marchés précurseurs candidats, décalages et corrélations indicatives.
- **Agent 3 / M5** : Google Trends observé, catalogue OFF/CAA exploratoire, récupération hybride BM25 + ChromaDB, Qwen et contrôles de provenance.
- **Orchestrateur** : `POST /v1/sillage/analyze`.
- **Chat Smart** : `POST /v1/sillage/chat`, contexte M1–M5, historique géré par le client et filtrage documentaire distinct de la date des analyses.
- **Collecteur** : import de CSV fournis en amont et tâche Windows ; il **ne télécharge pas** Google Trends par lui-même.

## Installation locale (Windows Git Bash)

Prérequis : Python 3.12, Git, Ollama pour les options LLM et embeddings.
Depuis la racine du dossier, dans un environnement Python propre :

```bash
py -3.12 -m venv .venv
source .venv/Scripts/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
ollama pull qwen3.5:4b
ollama pull nomic-embed-text
```

La compatibilité de l'ensemble des dépendances doit être vérifiée par une installation neuve. Pour les modèles M2/M3 et les données, voir la revue des fichiers sous `release_review/` et les documentations des modules.

## Démarrer l'API

```bash
export SILLAGE_QWEN_PROVIDER=ollama
export SILLAGE_QWEN_MODEL=qwen3.5:4b
export SILLAGE_M5_RETRIEVAL=hybrid
export SILLAGE_M5_REQUIRE_VECTOR=true
python -m uvicorn sillage_api:app --host 127.0.0.1 --port 8000
```

Documentation Swagger : http://127.0.0.1:8000/docs

Sans index vectoriel persistant et sans corpus documentaire admissible, choisir `SILLAGE_M5_RETRIEVAL=lexical` et ne pas imposer `SILLAGE_M5_REQUIRE_VECTOR`.

## Vérification

```bash
python -m pytest agent1_release/tests agent2_m4/tests agent3_m5/tests pipeline_daily/tests -q
python -c "from sillage_api import app; print(sorted(app.openapi()['paths']))"
```

Les tests de recherche sans index doivent être lancés en mode lexical. Exemples métiers : `pistachio`, `matcha`, `dubai_chocolate` à `as_of_month=2026-10`.

## Conditions de publication

Ce dossier rassemble aussi des artefacts/données **locaux** dont la redistribution n'est pas automatiquement autorisée. Leur présence locale ne les rend pas publiables sur GitHub.

- Les bases SQLite et ChromaDB sont générées et restent ignorées par Git.
- Les candidats OFF/CAA ne sont pas des preuves commerciales vérifiées.
- Les modèles, données GT150 et exports doivent passer la revue de droits/provenance.
- Une note marquée `internal_use_approved` ne doit pas être publiée dans un dépôt public sans autorisation explicite.
- Le RAG sur note interne dérivée ne constitue pas de validation externe indépendante.
- La chaîne de collecte importe des fichiers fournis par un export autorisé ; aucun fournisseur d'acquisition amont n'est encore connecté.

**Important :** `release_review/LOCAL_ASSEMBLY_MANIFEST.json` et `release_review/PUBLISH_GATE.md` documentent l'assemblage local. Vérifier les chemins et données nécessaires avant tout `git add`/`git push`.
'''

REQUIREMENTS = '''# Assemblage des dépendances déclarées par les modules.
# Vérifier la résolution et les versions dans un venv neuf avant publication.
-r agent_v1/requirements.txt
-r agent1_release/requirements.txt
-r agent2_m4/requirements.txt
-r agent3_m5/requirements.txt
-r agent3_m5/requirements-vector.txt
httpx
requests
pytest
'''

ENV_EXAMPLE = '''# Variables SILLAGE : aucune clé réelle ici
SILLAGE_ENV=development
SILLAGE_QWEN_PROVIDER=disabled
SILLAGE_QWEN_MODEL=qwen3.5:4b
SILLAGE_OLLAMA_HOST=http://127.0.0.1:11434
SILLAGE_M5_RETRIEVAL=lexical
SILLAGE_M5_REQUIRE_VECTOR=false
SILLAGE_M5_INDEX=agent3_m5/data/index.jsonl
SILLAGE_CHROMA_PATH=agent3_m5/data/chroma_db
SILLAGE_EMBED_MODEL=nomic-embed-text
# Définir les secrets uniquement dans l'environnement du déploiement
# SILLAGE_SHARED_API_KEY=
# SILLAGE_AGENT1_API_KEY=
'''


def skip_file(relative: Path) -> bool:
    if any(part in EXCLUDED_DIR_NAMES for part in relative.parts[:-1]):
        return True
    name = relative.name
    lowered = name.lower()
    if lowered in EXCLUDED_FILENAMES or (lowered.startswith('.env.') and lowered != '.env.example'):
        return True
    if lowered.endswith(EXCLUDED_SUFFIX_EXACT):
        return True
    if relative.suffix.lower() in EXCLUDED_SUFFIXES:
        return True
    return False


def is_review_candidate(relative: Path) -> bool:
    name = relative.name.lower()
    parts = {p.lower() for p in relative.parts}
    return (
        relative.suffix.lower() in FLAG_DATA_EXTS | FLAG_MODEL_EXTS
        or name.endswith(('.pdf', '.docx', '.pptx'))
        or bool(parts & {'raw', 'staging', 'off_split', 'private', 'confidential'})
        or relative.as_posix().startswith('agent_v1/data/')
        or 'gt150' in relative.as_posix().lower()
    )


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def collect(root: Path):
    gathered: dict[str, Path] = {}
    required_missing = []
    for rel in CORE_ROOT_FILES:
        p = root / rel
        if p.is_file():
            gathered[rel] = p
        else:
            required_missing.append(rel)
    # Important runtime dependency: Agent1 imports agent_v1.core and agent_v1.llm.
    for rel in CORE_DIRS:
        folder = root / rel
        if not folder.is_dir():
            required_missing.append(rel + '/')
            continue
        for p in folder.rglob('*'):
            if p.is_file() and not p.is_symlink():
                rp = p.relative_to(root)
                if not skip_file(rp):
                    gathered[rp.as_posix()] = p
    for rel in OPTIONAL_DIRS:
        folder = root / rel
        if folder.is_dir():
            for p in folder.rglob('*'):
                if p.is_file() and not p.is_symlink():
                    rp = p.relative_to(root)
                    if not skip_file(rp):
                        gathered[rp.as_posix()] = p
    for rel in OPTIONAL_ROOT_FILES:
        p = root / rel
        if p.is_file() and not skip_file(Path(rel)):
            gathered[rel] = p
    # Script itself for repeatable assembly, but no transient logs or outputs.
    p = root / 'assemble_sillage_smart_ia.py'
    if p.is_file():
        gathered['scripts/assemble_sillage_smart_ia.py'] = p
    return gathered, required_missing


def main():
    parser = argparse.ArgumentParser(description='Assemble une copie locale de SILLAGE Smart IA')
    parser.add_argument('--source', type=Path, default=Path.cwd(), help='Racine de sillage-ia')
    parser.add_argument('--target', type=Path, default=None, help='Dossier cible frère de sillage-ia')
    parser.add_argument('--dry-run', action='store_true', help='Inventaire uniquement, aucune copie')
    args = parser.parse_args()

    source = args.source.resolve()
    target = (args.target or (source.parent / 'sillage-smart-ia')).resolve()
    if source == target or source in target.parents or target in source.parents:
        raise SystemExit('La cible doit être un dossier frère du projet source, jamais imbriqué dedans.')
    if not (source / '.git').exists() or not (source / 'sillage_api.py').is_file():
        raise SystemExit('Lancer depuis le dossier du projet sillage-ia (avec .git et sillage_api.py).')

    files, missing = collect(source)
    required_runtime = ('agent_v1/core.py', 'agent_v1/llm.py', 'agent1_release/router.py',
                        'agent2_m4/router.py', 'agent3_m5/router.py', 'pipeline_daily/collector.py')
    missing.extend(rel for rel in required_runtime if rel not in files)
    missing = sorted(set(missing))
    total_bytes = sum(p.stat().st_size for p in files.values())
    risky_count = sum(is_review_candidate(Path(rel)) for rel in files)
    print('===== ASSEMBLAGE SILLAGE SMART IA =====')
    print('Source :', source)
    print('Cible :', target)
    print('Fichiers prévus :', len(files))
    print('Volume prévisionnel :', round(total_bytes / (1024*1024), 1), 'Mio')
    print('Fichiers à contrôler avant publication :', risky_count)
    print('Modules/fichiers indispensables manquants :', missing)
    if missing:
        raise SystemExit('ASSEMBLAGE ARRÊTÉ : éléments indispensables manquants.')
    if args.dry_run:
        print('MODE AUDIT : aucune copie effectuée.')
        return
    if target.exists() and any(target.iterdir()):
        raise SystemExit('La cible existe et n’est pas vide : refus d’écraser des fichiers. Utiliser un dossier cible vide.')
    target.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    manifest_files = []
    review_files = []
    by_area = Counter()
    large = []
    for i, (rel, src) in enumerate(sorted(files.items()), 1):
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        digest = sha256_file(dest)
        size = dest.stat().st_size
        if sha256_file(src) != digest:
            raise RuntimeError(f'La vérification SHA256 a échoué : {rel}')
        info = {'path': rel, 'bytes': size, 'sha256': digest, 'publication_review_required': is_review_candidate(Path(rel))}
        manifest_files.append(info)
        by_area[Path(rel).parts[0]] += 1
        if info['publication_review_required']:
            review_files.append(info)
        if size >= FLAG_LARGE_BYTES:
            large.append(info)
        if i % 200 == 0:
            print('Copies vérifiées :', i, '/', len(files))

    # Generate new top-level docs/config. Source README retained under a different name.
    if (source / 'README.md').is_file():
        legacy = target / 'docs' / 'README_SOURCE_PROJECT.md'
        legacy.parent.mkdir(exist_ok=True, parents=True)
        shutil.copy2(source / 'README.md', legacy)
    (target / 'README.md').write_text(README, encoding='utf-8')
    (target / '.gitignore').write_text(GITIGNORE, encoding='utf-8')
    (target / '.env.example').write_text(ENV_EXAMPLE, encoding='utf-8')
    # Required downstream pip-requirements missing? Don't silently claim reproducible install.
    req_missing = [p for p in ('agent_v1/requirements.txt','agent1_release/requirements.txt',
                               'agent2_m4/requirements.txt','agent3_m5/requirements.txt',
                               'agent3_m5/requirements-vector.txt') if not (target/p).is_file()]
    if req_missing:
        raise RuntimeError('Fichiers requirements absents : ' + ', '.join(req_missing))
    (target / 'requirements.txt').write_text(REQUIREMENTS, encoding='utf-8')

    review_dir = target / 'release_review'
    review_dir.mkdir(parents=True, exist_ok=True)
    record = {
        'assembled_utc': datetime.now(timezone.utc).isoformat(),
        'source_folder': str(source),
        'source_git_ref': None,
        'target_folder': str(target),
        'files_copied': len(manifest_files),
        'bytes_copied': sum(x['bytes'] for x in manifest_files),
        'source_files': manifest_files,
        'areas': dict(by_area),
        'publication_review_count': len(review_files),
        'large_files': large,
        'policy': 'LOCAL STAGING ONLY; no publication permission inferred; do not git add -A',
    }
    # Source git commit (optional, read-only).
    try:
        import subprocess
        result = subprocess.run(['git','rev-parse','HEAD'],cwd=source,capture_output=True,text=True,timeout=10)
        if result.returncode == 0:
            record['source_git_ref'] = result.stdout.strip()
    except (OSError, ValueError):
        pass
    (review_dir / 'LOCAL_ASSEMBLY_MANIFEST.json').write_text(
        json.dumps(record, ensure_ascii=False, indent=2), encoding='utf-8')
    publish_note = [
        '# GATE PUBLICATION — SILLAGE SMART IA', '',
        '**NON VALIDÉ POUR PUSH PUBLIC.** Assemblage local complet sous réserve de tests et droits.', '',
        f'- Fichiers copiés : **{len(files)}**',
        f'- Domaines : `{dict(by_area)}`',
        f'- Fichiers de données / modèles / documents à examiner : **{len(review_files)}**',
        f'- Fichiers > 48 Mio : **{len(large)}**', '',
        '## Dossiers critiques', '',
        '- `agent_v1/` : dépendance de fonctionnement de l’Agent 1, **ne pas supprimer**.',
        '- `M2/` et `M3/` : modèles gelés et historiques ; identifier précisément les poids utilisés avant publication.',
        '- `agent3_m5/data/raw/` : peut contenir des notes **internal_use_approved** non publiables.',
        '- `agent3_m5/data/staging/` : produits OFF / CAA non validés comme preuves.',
        '- `agent3_m5/data/chroma_db/` : index généré localement, pas un artefact portable à versionner.',
        '- `M2/data/` : vérifier les droits et la possibilité de redistribution du GT150.',
        '- `agent_v1/data/` : nécessaire à la démo ; vérifier son contenu avant Git.', '',
        '## Fichiers nécessitant une décision de publication', '',
    ]
    for info in review_files[:300]:
        publish_note.append(f'- `{info["path"]}` ({info["bytes"]} octets)')
    if len(review_files)>300:
        publish_note.append(f'- ... et {len(review_files)-300} autres : consulter LOCAL_ASSEMBLY_MANIFEST.json')
    publish_note += ['', '## Vérifications avant publication', '',
                     '- [ ] Tests unitaires et intégration dans le nouveau dossier',
                     '- [ ] Démarrage FastAPI et Swagger à partir du nouveau dossier',
                     '- [ ] Résolution des dépendances sur environnement virtuel neuf',
                     '- [ ] Présence des poids attendus avec SHA256 exact',
                     '- [ ] Relecture licences GT150, OFF, CAA, modèles et rapports',
                     '- [ ] Pas de secret / clé / note strictement interne dans Git',
                     '- [ ] Fichiers volumineux : Git LFS ou emplacement autorisé',
                     '- [ ] README et documentation scientifique validés',
                     '- [ ] git init et git add **seulement après la revue**',
                     '- [ ] Clone GitHub neuf et smoke test', '']
    (review_dir / 'PUBLISH_GATE.md').write_text('\n'.join(publish_note), encoding='utf-8')
    print('\n===== RESULTAT =====')
    print('ASSEMBLAGE LOCAL TERMINÉ')
    print('Fichiers copiés :', len(manifest_files))
    print('Fichiers à examiner pour publication :', len(review_files))
    print('Fichiers de plus de 48 Mio :', len(large))
    print('Détails :', review_dir / 'PUBLISH_GATE.md')
    print('Durée (s) :', round(time.monotonic() - start, 1))
    print('Git : aucun init, add, commit ou push effectué.')


if __name__ == '__main__':
    main()
