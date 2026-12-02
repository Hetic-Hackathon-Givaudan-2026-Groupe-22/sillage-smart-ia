#!/usr/bin/env python3
"""Finalisation contrôlée d'un dépôt public SILLAGE Smart IA.

Usage (racine sillage-smart-ia) :
  py -3.12 finaliser_sillage_smart_ia.py --prepare
  py -3.12 finaliser_sillage_smart_ia.py --verify
  py -3.12 finaliser_sillage_smart_ia.py --bundle-local

Ne fait ni commit, ni push, n'accorde aucune permission de publication.
Ne réentraîne jamais les modèles ni ne télécharge des données.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'release_review'
BUNDLE = ROOT.parent / 'sillage-smart-ia-assets-LOCAL-NOT-PUBLIC.zip'

# Sources de vérité : chemins réels des Settings de l'Agent 1.
REQUIRED_CODE = [
    'sillage_api.py', 'sillage_orchestrator.py', 'sillage_cross_summary.py',
    'sillage_chat.py', 'sillage_chat_guard.py', 'sillage_chat_citations.py',
    'sillage_collection_job.py', 'agent_v1/core.py',
    'agent1_release/router.py', 'agent1_release/models_runtime.py',
    'agent1_release/m1_input.py',
    'agent2_m4/router.py', 'agent2_m4/engine.py',
    'agent3_m5/router.py', 'agent3_m5/ingest.py',
    'agent3_m5/build_catalog.py', 'agent3_m5/build_vectors.py',
    'pipeline_daily/collector.py',
    'M2/SILLAGE_M2_V4/v43/run_v43.py',
    'M3/persistance_v2/src/predict_agent.py',
    'M3/optimisation_v3/src/enrichir_agent_v3.py',
    'M3/pretest_v31/src/consolider_agent.py',
]
ADDITIONAL_LOCAL_ASSETS = [
    'agent_v1/data/operational_m3_v31_18_reels.json',
    'agent3_m5/data/staging/off_candidates.jsonl',
    'agent3_m5/data/staging/caa_candidates.jsonl',
]
PRIVATE_PATTERNS = [
    r'(^|/)\.env$', r'(^|/)\.env\.(?!example$)',
    r'(^|/)private_raw/', r'(^|/)data/raw/',
    r'(^|/)chroma_db/', r'(^|/)collection\.lock$',
    r'(^|/)catalog\.sqlite3$', r'(^|/)\.git/',
    r'(^|/)sillage_pistachio_internal',
    r'(^|/)sillage_internal_pistachio',
    r'(^|/)release_review/', r'\.bak$', r'\.zip$',
]


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as fd:
        for chunk in iter(lambda: fd.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def relative(path):
    try:
        return Path(path).resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return 'EXTERNAL_PATH'


def source_assets():
    sys.path.insert(0, str(ROOT))
    from agent1_release.settings import Settings
    cfg = Settings.from_env()
    result = [(key, path) for key, path in cfg.paths().items()]
    result.extend((key, ROOT / key) for key in ADDITIONAL_LOCAL_ASSETS)
    return result


def get_git_index():
    proc = subprocess.run(['git', 'ls-files', '-z', '--cached'], cwd=ROOT, capture_output=True)
    if proc.returncode:
        return set()
    return {p.decode('utf-8', 'replace') for p in proc.stdout.split(b'\0') if p}


def run_git(*args, check=True):
    p = subprocess.run(['git', *args], cwd=ROOT, text=True, capture_output=True)
    if check and p.returncode:
        raise RuntimeError(f"git {' '.join(args)} : {p.stderr.strip()}")
    return p


def stage_new(paths):
    if not (ROOT / '.git').is_dir():
        raise SystemExit('Git non initialisé. Utiliser --stage-code du préparateur précédent.')
    for path in paths:
        if Path(path).is_file() or (ROOT / path).is_file():
            run_git('add', '--', str(path))


def write(path, content):
    target = ROOT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and target.read_text(encoding='utf-8', errors='replace') == content:
        return False
    if path == 'README.md' and target.exists():
        backup = OUT / 'README_BAK_BEFORE_FINAL.md'
        if not backup.exists():
            backup.parent.mkdir(exist_ok=True, parents=True)
            backup.write_bytes(target.read_bytes())
    target.write_text(content, encoding='utf-8', newline='\n')
    return True


def api_paths():
    from sillage_api import app
    schema = app.openapi()
    items = []
    for path, methods in sorted(schema.get('paths', {}).items()):
        if not path.startswith('/v1/'):
            continue
        for method, operation in sorted(methods.items()):
            if method in ('get', 'post', 'put', 'patch', 'delete'):
                items.append((method.upper(), path, operation.get('summary', '')))
    return items


def prepare():
    OUT.mkdir(exist_ok=True)
    if not (ROOT / 'sillage_api.py').is_file():
        raise SystemExit('Placez ce fichier à la racine du dossier sillage-smart-ia.')
    paths = api_paths()
    required_routes = {
        '/v1/agent1/run', '/v1/agent1/demo/analyze',
        '/v1/agent2/analyze', '/v1/agent3/report',
        '/v1/sillage/analyze', '/v1/sillage/chat',
    }
    if not required_routes.issubset({p for _, p, _ in paths}):
        raise SystemExit('API incomplète : routes métier obligatoires introuvables.')
    content = '''# SILLAGE Smart IA — Givaudan Hackathon 2026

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
'''
    changed = []
    for path, value in [
        ('README.md', content),
        ('requirements-release.txt', '''# Environnement de démonstration Windows Python 3.12.
# Conserver les contraintes propres aux sous-modules (tester pip check).
-r agent1_release/requirements.txt
-r agent2_m4/requirements.txt
-r agent3_m5/requirements.txt
-r agent3_m5/requirements-vector.txt
'''),
        ('.env.example', '''# SILLAGE : développement local (aucune clé réelle)
SILLAGE_ENV=development
SILLAGE_QWEN_PROVIDER=disabled
SILLAGE_QWEN_MODEL=qwen3.5:4b
SILLAGE_OLLAMA_HOST=http://127.0.0.1:11434
SILLAGE_M5_RETRIEVAL=lexical
SILLAGE_M5_REQUIRE_VECTOR=false
# En production : gérer HTTPS, clés, CORS et authentification hors Git.
'''),
        ('docs/ASSETS_ET_REPRODUCTIBILITE.md', '''# Artefacts gelés, données et reproductibilité

## Principe

La **réussite des tests locaux** ne prouve pas qu'un clone du Git public contient les poids, les sources GT150 et les exports OFF/CAA. L'utilisation et la redistribution de ces éléments sont deux choses distinctes. Les SHA-256 garantissent l'intégrité, **pas** les droits de publication.

## Jeu minimal requis pour reproduire le test gelé M1 → M2 → M3

Les chemins des neuf artefacts sont déclarés dans `agent1_release/settings.py`. Le test `/v1/agent1/run` nécessite le GT150 gelé, le modèle M2 V4.3, les poids M3 V1/V2/V3, la logistique V2, les rapports/manifestes et des événements M1 authentiques. Les 18 cas de démonstration sont dans `agent_v1/data/operational_m3_v31_18_reels.json`.

Sur l'ordinateur qui possède les originaux, créer **un paquet local séparé de Git**, après revue d'autorisation de transfert à l'équipe :

```bash
py -3.12 finaliser_sillage_smart_ia.py --bundle-local
```

Le fichier est généré **à côté** du dépôt, sous le nom `sillage-smart-ia-assets-LOCAL-NOT-PUBLIC.zip`. Il contient un manifeste SHA-256 des fichiers. Pour restaurer dans le clone sur un ordinateur autorisé :

```bash
py -3.12 scripts/runtime_assets.py restore --bundle /chemin/autorise/sillage-smart-ia-assets-LOCAL-NOT-PUBLIC.zip
py -3.12 agent1_release/scripts/preflight.py --strict
```

**Ne pas envoyer ce paquet sur le GitHub public sans examen des droits** (Google Trends, sources OFF/CAA, modèles, accords du hackathon). Il est également possible de distribuer les fichiers publiables via un stockage autorisé de l'équipe puis de vérifier leurs empreintes.

## Reconstruction M5

`agent3_m5/build_catalog.py` permet de reconstruire le catalogue SQLite local à partir d'exports OFF/CAA obtenus légalement et dans le format attendu (se référer au README du module). Ne pas committer `catalog.sqlite3`, les captures/exports `raw`, les index Chroma ou des documents internes. Recréer le corpus documentaire approuvé avec `agent3_m5/ingest.py` et `agent3_m5/build_vectors.py`. Le nombre de candidats ne certifie pas l'existence de preuves indépendantes.

## Inférence et démo

- Sans les poids : API/doc peuvent démarrer selon le module, mais le runtime gelé `/run` ne sera pas pleinement opérationnel.
- Sans le catalogue M5 : les endpoints catalogue peuvent être incomplets ; ne pas inventer de résultats.
- Sans corpus RAG admissible : `NO_VERIFIABLE_DOCUMENT` est **attendu** ; la synthèse structurée M1–M4 peut rester disponible.
- Qwen/Ollama se charge séparément ; le coût CPU peut être élevé sans GPU.

## Dates

- `as_of_month=2026-10` : date de l'analyse gelée.
- `knowledge_cutoff_month=2026-12` : limite de connaissance documentaire du chat.
- La note interne créée le 02/12/2026 n'existait pas en octobre, ne doit pas être présentée comme une source indépendante et n'est pas automatiquement publiable.
'''),
        ('docs/RELEASE_PUBLISH_CHECKLIST.md', '''# Publication finale : checklist bloquante

- [x] Architecture : **3 agents, 1 FastAPI, 1 Swagger**.
- [x] Intégration locale `POST /v1/sillage/analyze` : les 3 agents présents et HTTP 200.
- [x] Chat historique/décembre : HTTP 200, contexte et 2 passages RAG dans 1 note dérivée.
- [x] Qwen local : `CHAT_ANSWER` obtenu ; citation IDs contrôlés, pas validation sémantique complète.
- [x] Inférence M2/M3 gelée à partir d'un événement M1 réel : 5 marchés ; modèle vérifié ; sans refit.
- [x] Collecteur Windows : tâche testée localement ; amont Google Trends non automatique.
- [ ] **Détecteur M1 réexécutable depuis clone** : son code/inputs doivent être contrôlés séparément ; l'événement M1 utilisé dans `/run` ne remplace pas ce test.
- [ ] Tous les fichiers de code requis présents **et versionnés** dans le nouveau repo.
- [ ] Droits de publication établis pour les poids/datasets/exports inclus dans le Git public.
- [ ] Archive locale d'artefacts remise à l'équipe par un canal autorisé si non publiables.
- [ ] Installation testée sur **clone neuf** avec les données autorisées.
- [ ] `.env` et jetons exclus ; endpoints protégés si l'API est exposée sur Internet.
- [ ] GitHub public créé dans l'organisation officielle et commit/push vérifiés.

**Statut :** VALIDATION LOCALE EFFECTUÉE / PUBLICATION AUTONOME EN ATTENTE DE CONTRÔLE. Ne pas cocher les étapes manquantes automatiquement.
'''),
    ]:
        if write(path, value):
            changed.append(path)

    routes = ['# Contrat des routes réellement exposées par FastAPI', '',
              'Toutes les routes ci-dessous appartiennent à **une seule** application `sillage_api:app`.', '',
              '| Méthode | Route | Description Swagger |', '|---|---|---|']
    for method, path, title in paths:
        routes.append(f'| `{method}` | `{path}` | {str(title).replace("|", "/")} |')
    routes += ['', 'Swagger interactif : `/docs` ; schéma : `/openapi.json`.',
               'Les chemins des routeurs agents ne sont pas des serveurs distincts.', '']
    if write('docs/ROUTES_OPENAPI.md', '\n'.join(routes)):
        changed.append('docs/ROUTES_OPENAPI.md')

    # Un petit contrôle statique qui peut tourner sur CI sans jeux privés.
    workflow = '''name: Source and documentation checks
on:
  push:
  pull_request:
jobs:
  source-check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - name: Syntaxe Python sans données privées
        run: |
          python -m compileall -q agent1_release agent2_m4 agent3_m5 agent_v1 pipeline_daily sillage_api.py sillage_orchestrator.py sillage_chat.py
      - name: Vérifier fichiers essentiels
        run: |
          python finaliser_sillage_smart_ia.py --verify-source
'''
    if write('.github/workflows/source_checks.yml', workflow):
        changed.append('.github/workflows/source_checks.yml')

    # Garde-fous supplémentaires, sans enlever l'existant.
    gi = ROOT / '.gitignore'
    original = gi.read_text(encoding='utf-8', errors='replace') if gi.exists() else ''
    marker = '# BEGIN SILLAGE PUBLIC RELEASE SAFETY'
    if marker not in original:
        appendix = '''\n# BEGIN SILLAGE PUBLIC RELEASE SAFETY
**/.env
**/.env.*
!**/.env.example
**/private_raw/
**/data/raw/
**/chroma_db/
**/collection.lock
**/catalog.sqlite3
**/vector_store/
**/*.sqlite3-wal
**/*.sqlite3-shm
release_review/
*.bak
*.zip
# END SILLAGE PUBLIC RELEASE SAFETY
'''
        gi.write_text(original.rstrip() + '\n' + appendix, encoding='utf-8')
        changed.append('.gitignore')

    # Réutilise les fonctions de pack/restore qui portent un manifeste SHA.
    helper_source = Path(__file__).parent / 'scripts/runtime_assets.py'
    if not helper_source.is_file():
        helper = '''"""Paquet local d'artefacts SILLAGE (jamais Git public sans droits)."""
import argparse, hashlib, json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BUNDLE = ROOT.parent / 'sillage-smart-ia-assets-LOCAL-NOT-PUBLIC.zip'
import sys
sys.path.insert(0, str(ROOT))
from agent1_release.settings import Settings
ADDITIONAL = (
    'agent_v1/data/operational_m3_v31_18_reels.json',
    'agent3_m5/data/staging/off_candidates.jsonl',
    'agent3_m5/data/staging/caa_candidates.jsonl',
)
def entries():
    result = []
    for name,p in Settings.from_env().paths().items():
        rel=p.resolve().relative_to(ROOT).as_posix()
        result.append((name,rel))
    result.extend(('additional',x) for x in ADDITIONAL)
    return result

def sha(data): return hashlib.sha256(data).hexdigest()
def pack(bundle):
    if bundle.exists(): raise SystemExit('Archive déjà existante : ' + str(bundle))
    paths=entries(); missing=[p for _,p in paths if not (ROOT/p).is_file()]
    if missing: raise SystemExit('Fichiers absents : ' + ', '.join(missing))
    manifest=[]
    with ZipFile(bundle,'w',ZIP_DEFLATED,compresslevel=5,allowZip64=True) as z:
        for role,rel in paths:
            data=(ROOT/rel).read_bytes()
            z.writestr(rel,data)
            manifest.append({'role':role,'path':rel,'bytes':len(data),'sha256':sha(data)})
        z.writestr('ASSET_MANIFEST.json',json.dumps({'version':1,'files':manifest},indent=2))
    print('Archive locale créée :', bundle, 'SHA256 :',sha(bundle.read_bytes()))
def restore(bundle):
    if not bundle.is_file(): raise SystemExit('Archive introuvable : '+str(bundle))
    with ZipFile(bundle) as z:
        manifest=json.loads(z.read('ASSET_MANIFEST.json'))
        wanted={p for _,p in entries()}
        records=manifest.get('files',[])
        if manifest.get('version')!=1 or {x.get('path') for x in records}!=wanted or len(records)!=len(wanted):
            raise SystemExit('Manifeste incomplet/non conforme')
        for x in records:
            rel=x['path']; data=z.read(rel)
            if len(data)!=x['bytes'] or sha(data)!=x['sha256']:
                raise SystemExit('Empreinte invalide : '+rel)
        for x in records:
            rel=x['path']; dst=ROOT/rel
            if dst.exists() and sha(dst.read_bytes())!=x['sha256']:
                raise SystemExit('Refus d’écraser un fichier différent : '+rel)
        for x in records:
            rel=x['path']; dst=ROOT/rel
            if not dst.exists():
                dst.parent.mkdir(parents=True,exist_ok=True)
                dst.write_bytes(z.read(rel))
            print('Conforme :',rel)
    print('12 ressources restaurées et contrôlées')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['pack','restore']);p.add_argument('--bundle',type=Path,default=DEFAULT_BUNDLE)
    a=p.parse_args();pack(a.bundle.resolve()) if a.action=='pack' else restore(a.bundle.resolve())
'''
        write('scripts/runtime_assets.py', helper)
        changed.append('scripts/runtime_assets.py')

    # Toujours garder la configuration locale réelle hors du stage public.
    conf = ROOT / 'automation/collection_config.json'
    if conf.is_file():
        try:
            data = json.loads(conf.read_text(encoding='utf-8-sig'))
            def sanitize(v, key=''):
                if isinstance(v, dict): return {k:sanitize(x,k) for k,x in v.items()}
                if isinstance(v, list): return [sanitize(x,key) for x in v]
                if isinstance(v,str) and (re.search(r'(?i)secret|token|key|password',key) or
                                          re.search(r'(?i)([a-z]:\\|/users/|\\\\|C:/Users/)',v)):
                    return 'RECONFIGURER_LOCALEMENT'
                return v
            example = json.dumps(sanitize(data), ensure_ascii=False, indent=2)+'\n'
            if write('automation/collection_config.example.json',example):
                changed.append('automation/collection_config.example.json')
        except (OSError,ValueError) as e:
            print('AVERTISSEMENT : configuration automatisation non parsable :',type(e).__name__)

    if (ROOT/'.git').is_dir():
        stage_new([*changed, 'README.md','requirements-release.txt','.env.example',
                   'docs/ASSETS_ET_REPRODUCTIBILITE.md','docs/RELEASE_PUBLISH_CHECKLIST.md',
                   'docs/ROUTES_OPENAPI.md','.github/workflows/source_checks.yml',
                   'scripts/runtime_assets.py', 'finaliser_sillage_smart_ia.py'])
        print('Documents de livraison ajoutés au stage Git (code et textes seulement).')
    else:
        print('Git non initialisé : fichiers créés mais non stagés.')
    print('Routes OpenAPI :',len(paths))
    print('Documents créés ou mis à jour :',len(changed))
    print('Puis lancer : py -3.12 finaliser_sillage_smart_ia.py --verify')


def verify(source_only=False):
    absent = [x for x in REQUIRED_CODE if not (ROOT/x).is_file()]
    if absent:
        print('FICHIERS DE CODE MANQUANTS :',*absent,sep='\n  ')
    checked = get_git_index()
    if source_only:
        print('SOURCES :',len(REQUIRED_CODE),'attendues,',len(absent),'absentes')
        return 2 if absent else 0
    not_staged = [x for x in REQUIRED_CODE if x not in checked]
    if not_staged:
        print('CODE NON INDEXÉ PAR GIT :',*not_staged,sep='\n  ')
    forbidden = [p for p in sorted(checked)
                 if any(re.search(expr,p,re.I) for expr in PRIVATE_PATTERNS)]
    if forbidden:
        print('FICHIERS INTERDITS DANS GIT :',*forbidden[:35],sep='\n  ')
    giant = [(n,(ROOT/n).stat().st_size/1048576) for n in checked if (ROOT/n).is_file() and (ROOT/n).stat().st_size>=99*1048576]
    if giant:
        print('FICHIERS >=99 Mio DANS GIT :',giant)
    checks = [(key,relative(p),p.is_file(),digest(p) if p.is_file() else '') for key,p in source_assets()]
    missing_assets = [(key,rel) for key,rel,ok,_ in checks if not ok]
    print('Artefacts locaux :',len(checks)-len(missing_assets),'/',len(checks))
    print('Fichiers indexés Git :',len(checked))
    print('Code requis absent :',len(absent),'| non indexé :',len(not_staged))
    print('Fichiers sensibles dans Git :',len(forbidden),'| >99 Mio :',len(giant))
    mismatch = []
    try:
        from agent1_release.scripts.preflight import audit
        from agent1_release.settings import Settings
        a = audit(Settings.from_env())
        mismatch = a['errors']
        print('Préflight Agent 1 :',a['status'])
        if mismatch: print('Problèmes Agent 1 :',*mismatch,sep='\n  ')
    except Exception as exc:
        mismatch.append(f'{type(exc).__name__}: {exc}')
    if (ROOT/'.git').is_dir():
        diff=run_git('diff','--cached','--check',check=False)
        if diff.returncode:
            print('GIT DIFF CHECK :',diff.stdout[:1500],diff.stderr[:500])
    status='PASS_LOCAL' if not(absent or not_staged or forbidden or giant or mismatch or missing_assets) else 'BLOCKED'
    print('STATUT:',status)
    print('ATTENTION: PASS_LOCAL ne prouve pas qu’un clone Git public contient les datasets/poids.')
    OUT.mkdir(exist_ok=True)
    (OUT/'FINAL_GIT_GATE.json').write_text(json.dumps({
        'status':status,'code_missing':absent,'code_not_staged':not_staged,
        'forbidden_in_git':forbidden,'oversized':giant,'agent1_issues':mismatch,
        'assets_missing_local':missing_assets,'artifact_manifest':[
            {'role':a,'path':b,'exists':c,'sha256':d} for a,b,c,d in checks],
        'git_index_count':len(checked),
        'public_clone_self_contained':False,
        'explanation':'Ressources non publiables nécessitent livraison/restauration autorisée séparée.'
    },indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    return 0 if status=='PASS_LOCAL' else 2


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--prepare',action='store_true')
    group.add_argument('--verify',action='store_true')
    group.add_argument('--verify-source',action='store_true')
    group.add_argument('--bundle-local',action='store_true')
    args=parser.parse_args()
    if args.prepare:prepare()
    elif args.verify:return verify()
    elif args.verify_source:return verify(source_only=True)
    elif args.bundle_local:
        helper=ROOT/'scripts/runtime_assets.py'
        if not helper.is_file():raise SystemExit('Exécuter --prepare avant --bundle-local')
        sub=subprocess.run([sys.executable,str(helper),'pack'],cwd=ROOT)
        return sub.returncode
    return 0

if __name__=='__main__':
    raise SystemExit(main())
