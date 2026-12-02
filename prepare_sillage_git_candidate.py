#!/usr/bin/env python3
"""Préparer un commit *code* public SILLAGE, avec approbation explicite des assets.

Usage (racine sillage-smart-ia):
  py -3.12 prepare_sillage_git_candidate.py --plan
  py -3.12 prepare_sillage_git_candidate.py --stage-code
  # Éditer release_review/PUBLIC_ASSET_APPROVALS.csv, une preuve par asset.
  py -3.12 prepare_sillage_git_candidate.py --stage-approved-assets
  py -3.12 prepare_sillage_git_candidate.py --verify-staged

Pas de push, commit, réseau ou écriture dans les modèles. Un stage de code seul
ne constitue pas une release autonome : runtime assets restent nécessaires.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REVIEW = ROOT / "release_review"
REGISTER = REVIEW / "PUBLIC_ASSET_APPROVALS.csv"
SUMMARY = REVIEW / "GIT_CANDIDATE_SUMMARY.md"

AREAS = {
    "agent1_release", "agent2_m4", "agent3_m5", "agent_v1", "M2", "M3",
    "pipeline_daily", "automation", "docs", "examples", "scripts", "tests", "equipe_tech"
}
SKIP_DIRS = {
    ".git", ".venv", "venv", "__pycache__", ".pytest_cache", ".mypy_cache",
    ".ruff_cache", ".tox", "node_modules", ".idea", ".vscode", "release_review",
    "data", "runs", "private_raw", "raw", "staging", "off_split", "archive", "inbox",
    "historique_codes", "historique", "old", "backup", "chroma_db", "logs"
}
CODE_EXTS = {".py", ".md", ".rst", ".sh", ".ps1", ".toml", ".ini", ".cfg", ".yml", ".yaml", ".tex", ".html", ".css", ".js"}
TOP_LEVEL = {"README.md", "requirements.txt", ".gitignore", ".env.example", "LICENSE", "LICENSE.md", "LICENSE.txt", "Dockerfile", "docker-compose.yml", "compose.yml", "pyproject.toml", "pytest.ini", "Makefile"}
BAD_NAMES = {".env", "credentials.json", "secrets.json", "token.json", "service-account.json", "service_account.json"}
ASSET_EXTS = {".csv", ".tsv", ".jsonl", ".parquet", ".feather", ".xlsx", ".sqlite3", ".db", ".joblib", ".pkl", ".pickle", ".pt", ".pth", ".onnx", ".h5", ".keras", ".safetensors", ".npz", ".npy", ".bin", ".pdf", ".json"}
MAX_GIT_BLOB = 99 * 1024 * 1024
FIELDS = ["path", "bytes", "sha256", "role", "decision", "permission_evidence"]
SUSPICIOUS = [
    ("private_key", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    ("github_pat", re.compile(r"\b(?:ghp_|github_pat_)[a-zA-Z0-9_]{15,}")),
    ("aws_access", re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b")),
    ("openai_key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("token_assignment", re.compile(r"(?im)^\s*(?:SILLAGE_\w*(?:API_KEY|SECRET|TOKEN)|OPENAI_API_KEY)\s*=\s*['\"]?(?!\s*(?:\#|$|change|your|example|placeholder|ollama))[^\s'\"]{9,}")),
]


def relative(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


# Fichiers conserves localement, non prepares pour Git public.
PUBLICATION_QUARANTINE = {
    'M2/SILLAGE_M2_V4/v41/README_DEMARRER.md',
    'M2/SILLAGE_M2_V4/v43/README_DEMARRER.md',
    'M2/SILLAGE_M2_V4/v43/evaluation_finale/README_TEST_FINAL.md',
    'M2/SILLAGE_M2_V4/validation_synthetique/README_COMMENCER_ICI.md',
    'M3/persistance_v2/README.md',
    'M3/release_final_20261202/source_snapshot/M3/persistance_v2/README.md',
    'agent1_release/.env.example',
    'agent3_m5/.env.example',
    'docs/README_SOURCE_PROJECT.md',
    'pipeline_daily/README.md',
    'pipeline_daily/deploy/windows_daily.ps1',
}

def is_safe_code(p: Path) -> bool:
    r = p.relative_to(ROOT)
    if r.as_posix() in PUBLICATION_QUARANTINE:
        return False
    if p.name in BAD_NAMES or p.name.endswith((".bak", ".tmp", ".log")):
        return False
    if len(r.parts) == 1:
        return p.name in TOP_LEVEL or (p.suffix == ".py" and p.name.startswith(("sillage_", "prepare_sillage_", "assemble_sillage_", "test_sillage_")))
    if r.parts[0] not in AREAS or any(s in SKIP_DIRS for s in r.parts[:-1]):
        return False
    if p.name == ".env.example":
        return True
    if p.name in {"Dockerfile", "Makefile", "requirements.txt", ".dockerignore"} or p.name.startswith("requirements-") and p.name.endswith(".txt"):
        return True
    if p.suffix in CODE_EXTS:
        return True
    return False


def enumerate_code():
    out = []
    for here, dirs, names in os.walk(ROOT):
        parent = Path(here)
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        for name in sorted(names):
            p = parent / name
            if is_safe_code(p):
                out.append(p)
    return out


def get_critical_assets():
    assets = {}
    def add(path, role):
        try:
            abs_path = path.resolve()
            rel = abs_path.relative_to(ROOT).as_posix()
        except ValueError:
            assets[f"EXTERNAL:{role}"] = (None, role)
            return
        assets[rel] = (abs_path, role)
    try:
        sys.path.insert(0, str(ROOT))
        from agent1_release.settings import Settings
        for key, path in Settings.from_env().paths().items():
            add(path, "AGENT1_RUNTIME:" + key)
    except Exception as exc:
        assets["AGENT1_SETTINGS_UNAVAILABLE"] = (None, "ERROR:" + str(exc))
    add(ROOT / "agent_v1/data/operational_m3_v31_18_reels.json", "AGENT1_DEMO_18_CASES")
    # Inputs M5 : la DB SQLite est générée et ne doit pas être publiée.
    for rel, role in [
        ("agent3_m5/data/catalog.sqlite3", "M5_GENERATED_DATABASE_EXCLUDE"),
        ("agent3_m5/data/staging/off_candidates.jsonl", "M5_INPUT_OFF_CANDIDATES_REVIEW"),
        ("agent3_m5/data/staging/caa_candidates.jsonl", "M5_INPUT_CAA_CANDIDATES_REVIEW"),
        ("automation/collection_config.json", "AUTOMATION_CONFIGURATION_REVIEW"),
    ]:
        add(ROOT / rel, role)
    return assets


def read_approvals():
    if not REGISTER.is_file():
        return {}
    with REGISTER.open(encoding="utf-8-sig", newline="") as f:
        return {r["path"]: r for r in csv.DictReader(f)}


def make_approvals(critical):
    REVIEW.mkdir(exist_ok=True)
    original = read_approvals()
    rows = []
    for rel, (p, role) in sorted(critical.items()):
        existing = original.get(rel, {})
        is_file = bool(p and p.is_file())
        sha = digest(p) if is_file else ""
        same = sha and sha == existing.get("sha256")
        rows.append({
            "path": rel,
            "bytes": p.stat().st_size if is_file else "",
            "sha256": sha,
            "role": role,
            # Keep decisions only if the underlying bytes are unchanged.
            "decision": existing.get("decision", "PENDING_REVIEW") if same else "PENDING_REVIEW",
            "permission_evidence": existing.get("permission_evidence", "") if same else "",
        })
    with REGISTER.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    return rows


def git(*args, capture=True, check=True):
    return subprocess.run(["git", *args], cwd=ROOT, text=True, capture_output=capture, check=check)


def scan_code(paths):
    warnings = []
    for p in paths:
        if p.stat().st_size > 5 * 1024 * 1024:
            warnings.append((relative(p), "SOURCE_OVER_5MIB"))
            continue
        try:
            s = p.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            warnings.append((relative(p), "UNREADABLE"))
            continue
        for label, rgx in SUSPICIOUS:
            if rgx.search(s):
                warnings.append((relative(p), "POTENTIAL_SECRET:" + label))
        if re.search(r"[A-Za-z]:\\\\?Users\\\\?[^\s\\\\]+", s, re.I):
            warnings.append((relative(p), "WINDOWS_ABSOLUTE_USER_PATH"))
    return warnings


def plan():
    assert (ROOT / "sillage_api.py").is_file(), "Placez le script à la racine de sillage-smart-ia"
    code = enumerate_code()
    critical = get_critical_assets()
    assets = make_approvals(critical)
    warnings = scan_code(code)
    approved = [x for x in assets if x["decision"] == "APPROVED_PUBLIC" and x["permission_evidence"]]
    needed = [x for x in assets if x["role"].startswith(("AGENT1_RUNTIME:", "AGENT1_DEMO"))]
    not_ready = [x for x in needed if x not in approved]
    big = [x for x in assets if x["bytes"] and int(x["bytes"]) >= MAX_GIT_BLOB]
    lines = [
        "# SILLAGE Smart IA — inventaire de préparation Git", "",
        f"- Code/doc sélectionné : **{len(code)} fichiers** (pas encore un commit).",
        f"- Ressources clés à revue : **{len(assets)}**.",
        f"- Artefacts Agent 1 obligatoires sans approbation enregistrée : **{len(not_ready)}**.",
        f"- Ressources clés de taille ≥ 99 Mio : **{len(big)}**.",
        f"- Alertes scanner sur code : **{len(warnings)}** ; à examiner manuellement.", "",
        "## Ressources obligatoires pour une installation autonome", "",
        "| Statut | Chemin | Rôle |", "|---|---|---|",
    ]
    for x in needed:
        state = "APPROUVÉ" if x in approved else "À AUTORISER"
        if not x["sha256"]:
            state = "MANQUANT"
        lines.append(f"| {state} | `{x['path']}` | `{x['role']}` |")
    lines += ["", "## Ressources M5 et automatisation", "",
              "La base SQLite M5 est un artefact généré, **non** une source à pousser."
              " Les exports OFF/CAA nécessitent vérification de droits et procédure de reconstruction du catalogue.", "",
              "## Alertes à vérifier", ""]
    for rel, why in warnings[:80]:
        lines.append(f"- `{rel}` : {why}")
    if len(warnings) > 80:
        lines.append(f"- … et {len(warnings)-80} alertes supplémentaires")
    lines += ["", "## Règles", "",
              "- Ne pas déclarer la release autonome si les ressources nécessaires ne sont pas livrées ou récupérables par procédure autorisée et vérifiée.",
              "- Ne pas publier des notes `internal_use_approved`, des secrets, les bases locales ou les fichiers `private_raw`.",
              "- `APPROVED_PUBLIC` nécessite une preuve de droit et une revue humaine ; la vérification d'intégrité ne donne pas une licence.",
              "- Le détecteur M1 complet n'est **pas certifié** par le test `/agent1/run` : il ne fait que consommer les événements M1.",
              "- Un stage de code n'est PAS une release finale."]
    SUMMARY.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("Code/doc sélectionné :", len(code))
    print("Ressources clés à examiner :", len(assets))
    print("Ressources runtime Agent 1 non approuvées :", len(not_ready))
    print("Alertes sur code :", len(warnings))
    print("Rapport :", relative(SUMMARY))
    print("Registre modifiable :", relative(REGISTER))
    return code, assets, warnings


def stage_code():
    code, _, warnings = plan()
    if warnings:
        raise SystemExit("BLOQUÉ : examiner les alertes dans GIT_CANDIDATE_SUMMARY.md avant de stage")
    if not (ROOT / ".git").exists():
        git("init", "-b", "main")
    if code:
        paths = [relative(p) for p in code]
        for i in range(0, len(paths), 70):
            git("add", "--", *paths[i:i+70])
    print("Code stage (sans données / modèles) :", len(code))
    print("ATTENTION : commit/push INTERDIT avant décision sur les assets nécessaires.")
    print("Voir : git diff --cached --stat et git diff --cached --name-only")


def stage_approved_assets():
    if not (ROOT / ".git").exists():
        raise SystemExit("Exécuter --stage-code d'abord")
    critical = get_critical_assets()
    existing = read_approvals()
    staged = []
    for rel, (path, role) in sorted(critical.items()):
        row = existing.get(rel, {})
        if row.get("decision") != "APPROVED_PUBLIC" or not row.get("permission_evidence", "").strip():
            continue
        if role.startswith("M5_GENERATED_DATABASE"):
            raise SystemExit("Base générée interdite à la publication : " + rel)
        if not path or not path.is_file() or digest(path) != row.get("sha256"):
            raise SystemExit("Ressource changée/absente, nouvelle revue nécessaire : " + rel)
        if path.stat().st_size >= MAX_GIT_BLOB:
            raise SystemExit("Fichier ≥99Mio (utiliser une distribution autorisée spécifique) : " + rel)
        git("add", "-f", "--", rel)
        staged.append(rel)
    print("Assets approuvés + empreinte vérifiée, ajoutés :", len(staged))
    for rel in staged:
        print("  +", rel)
    print("Cela n'autorise pas de push avant recette clone et inspection staged.")


def verify_staged():
    if not (ROOT / ".git").exists():
        raise SystemExit("Aucun dépôt Git initialisé")
    r = git("-c", "core.quotepath=false", "diff", "--cached", "--name-only", "--diff-filter=ACMR")
    names = [x for x in r.stdout.splitlines() if x]
    if not names:
        raise SystemExit("Aucun fichier staged")
    allowed_code = {relative(p) for p in enumerate_code()}
    approved = {
        k for k, v in read_approvals().items()
        if v.get("decision") == "APPROVED_PUBLIC" and v.get("permission_evidence", "").strip()
    }
    rogue = [name for name in names if name not in allowed_code and name not in approved]
    warnings = scan_code([ROOT / n for n in names if (ROOT / n).is_file() and n in allowed_code])
    large = [n for n in names if (ROOT / n).is_file() and (ROOT / n).stat().st_size >= MAX_GIT_BLOB]
    check = git("diff", "--cached", "--check", check=False)
    print("Staged :", len(names), "| hors liste autorisée :", len(rogue), "| alertes :", len(warnings), "| >=99Mio :", len(large))
    if rogue:
        print("HORS LISTE :", *rogue[:50], sep="\n  ")
    if warnings:
        print("ALERTES :", *[f"{name} : {kind}" for name, kind in warnings[:50]], sep="\n  ")
    if large:
        print("TROP GROS :", *large, sep="\n  ")
    if check.returncode:
        print("DIFF CHECK :", check.stdout, check.stderr)
    if rogue or warnings or large or check.returncode:
        raise SystemExit("STAGED NON APPROUVÉ POUR PUSH")
    print("Staged : contrôle technique réussi. Droits, contenu, sécurité et tests clone restent à valider.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--plan", action="store_true")
    g.add_argument("--stage-code", action="store_true")
    g.add_argument("--stage-approved-assets", action="store_true")
    g.add_argument("--verify-staged", action="store_true")
    args = p.parse_args()
    if args.plan:
        plan()
    elif args.stage_code:
        stage_code()
    elif args.stage_approved_assets:
        stage_approved_assets()
    else:
        verify_staged()


if __name__ == "__main__":
    main()
