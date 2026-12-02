#!/usr/bin/env python3
"""SILLAGE Smart IA: evidence-based local release audit (NO git operations).

Copy this file to the ROOT of sillage-smart-ia, then run:
    py -3.12 sillage_smart_release_gate.py

It never changes model, corpus, application code or source repository.
Writes only release_review/FINAL_RELEASE_GATE.{md,json},
release_review/PUBLICATION_ASSET_REGISTER.csv and test logs.
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "release_review"

CORE = [
    "sillage_api.py", "sillage_orchestrator.py", "sillage_cross_summary.py",
    "sillage_chat.py", "sillage_chat_guard.py", "sillage_chat_citations.py",
    "sillage_collection_job.py", "agent1_release/router.py",
    "agent1_release/models_runtime.py", "agent1_release/settings.py",
    "agent_v1/core.py", "agent_v1/data/operational_m3_v31_18_reels.json",
    "agent2_m4/router.py", "agent3_m5/router.py", "agent3_m5/build_catalog.py",
    "pipeline_daily/collector.py", "automation/collection_config.json",
    "requirements.txt", ".env.example", "README.md", ".gitignore",
]
PYTEST_DIRS = [
    "agent1_release/tests", "agent2_m4/tests", "agent3_m5/tests",
    "pipeline_daily/tests", "tests",
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def test_process(name: str, cmd: list[str], env=None, timeout=600):
    """Record real command output, not merely a verbal 'tests passed'."""
    try:
        p = subprocess.run(cmd, cwd=ROOT, env=env, encoding="utf-8",
                           errors="replace", stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=timeout)
        content, status = p.stdout, p.returncode
    except subprocess.TimeoutExpired as e:
        content = str(e.stdout or b"") + "\nTIMEOUT: " + str(e)
        status = 124
    except OSError as e:
        content, status = str(e), 127
    (OUT / f"{name}.log").write_text(content, encoding="utf-8")
    return {"status": "PASS" if status == 0 else "FAIL", "returncode": status,
            "command": cmd, "log": f"release_review/{name}.log",
            "tail": content[-2400:]}


def default_assets():
    # The settings package is stdlib-only; no model is deserialized here.
    from agent1_release.settings import Settings, GT_SHA, M2_SHA, V1_SHA, V3_SHA
    cfg = Settings.from_env()
    expected = {"gt": GT_SHA, "m2_model": M2_SHA, "v1": V1_SHA, "v3": V3_SHA}
    try:
        v2_manifest = read_json(cfg.v2_manifest)
        if isinstance(v2_manifest, dict):
            expected["v2"] = v2_manifest.get("selected_model_weights_sha256")
            expected["v2_logistic"] = v2_manifest.get("logistic_baseline_portable_json_sha256")
    except (OSError, ValueError):
        pass

    result = []
    for key, path in cfg.paths().items():
        available = path.is_file()
        exp = expected.get(key)
        observed = sha256(path) if available and exp else None
        result.append({
            "name": key,
            "path": str(path),
            "relative_path": (
                path.relative_to(ROOT).as_posix() if path.is_relative_to(ROOT)
                else None
            ),
            "exists": available,
            "bytes": path.stat().st_size if available else None,
            "expected_sha256": exp,
            "actual_sha256": observed,
            "integrity": ("MISSING" if not available else
                          "MATCH" if exp and observed == exp else
                          "MISMATCH" if exp else "PRESENCE_ONLY"),
        })
    return result


def inspect_catalog():
    p = ROOT / "agent3_m5/data/catalog.sqlite3"
    if not p.is_file():
        return {"exists": False, "note": "Catalogue à reconstruire depuis des exports autorisés"}
    try:
        # Read-only: never alters the existing database.
        con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True)
        try:
            rows = con.execute(
                "SELECT source, COUNT(*) FROM candidates GROUP BY source ORDER BY source"
            ).fetchall()
        finally:
            con.close()
        return {"exists": True, "bytes": p.stat().st_size,
                "counts": {str(k): int(v) for k, v in rows},
                "publication": "REBUILD_OR_REVIEW; not automatically approved"}
    except (sqlite3.Error, OSError) as exc:
        return {"exists": True, "error": str(exc)}


def register_assets():
    manifest_path = OUT / "LOCAL_ASSEMBLY_MANIFEST.json"
    if not manifest_path.is_file():
        return {"found": False, "count": 0, "duplicates": []}
    manifest = read_json(manifest_path)
    listed = manifest.get("source_files", [])
    flagged = [x for x in listed if x.get("publication_review_required")]
    sha_map = collections.defaultdict(list)
    for item in listed:
        if item.get("bytes", 0) > 1024 * 1024:
            sha_map[item.get("sha256")].append(item["path"])
    duplicates = [paths for paths in sha_map.values() if len(paths) > 1]
    duplicates.sort(key=len, reverse=True)
    outcsv = OUT / "PUBLICATION_ASSET_REGISTER.csv"
    fields = ["path", "bytes", "sha256", "category", "publication_decision",
              "license_or_authorization_evidence", "delivery_method", "notes"]
    with outcsv.open("w", encoding="utf-8-sig", newline="") as fd:
        w = csv.DictWriter(fd, fieldnames=fields)
        w.writeheader()
        for item in sorted(flagged, key=lambda x: -int(x.get("bytes", 0))):
            name = item["path"]
            ext = Path(name).suffix.lower()
            category = ("MODEL_ARTIFACT" if ext in {
                ".joblib", ".pkl", ".pickle", ".onnx", ".pt", ".pth",
                ".h5", ".keras", ".safetensors", ".npz", ".npy"
            } else "GENERATED_DATABASE" if ext in {".sqlite3", ".db"}
                else "DOCUMENT" if ext in {".pdf", ".docx", ".pptx"}
                else "SOURCE_DATA_OR_DERIVED_EXPORT")
            w.writerow({"path": name, "bytes": item["bytes"],
                        "sha256": item.get("sha256", ""), "category": category,
                        "publication_decision": "PENDING_REVIEW",
                        "license_or_authorization_evidence": "",
                        "delivery_method": "UNDECIDED",
                        "notes": "Local existence does not imply public redistribution rights"})
    return {"found": True, "count": len(flagged),
            "register": "release_review/PUBLICATION_ASSET_REGISTER.csv",
            "duplicates": duplicates[:8]}


SMOKE_CODE = r'''
import json
from fastapi.testclient import TestClient
from sillage_api import app
client=TestClient(app)
paths=app.openapi()["paths"]
needed=["/v1/sillage/analyze","/v1/sillage/chat","/v1/agent1/run",
        "/v1/agent2/analyze","/v1/agent3/report"]
assert not [p for p in needed if p not in paths], needed
q={"topic_id":"pistachio","country_iso2":"FR","markets":["FR","JP"],
   "as_of_month":"2026-10","question":"Analyse les signaux."}
r=client.post("/v1/sillage/analyze",json=q)
assert r.status_code==200, r.text[:1000]
a=r.json()
assert all(x in a for x in ("agent1","agent2","agent3")), str(a.keys())
r=client.post("/v1/sillage/chat",json={**q,"knowledge_cutoff_month":"2026-12",
        "history":[],"use_llm":False})
assert r.status_code==200, r.text[:1000]
c=r.json()
assert c["data_availability"]["analysis_as_of_month"]=="2026-10"
assert c["data_availability"]["knowledge_cutoff_month"]=="2026-12"
print(json.dumps({"status":"PASS","openapi_paths":len(paths),
 "agents_present":list(x for x in ("agent1","agent2","agent3") if x in a),
 "chat_rag":c["data_availability"]["documentary_rag"]},ensure_ascii=False))
'''


def main():
    parser = argparse.ArgumentParser(description="Audit avant dépôt public : aucun commit")
    parser.add_argument("--skip-tests", action="store_true", help="Inventaire rapide")
    parser.add_argument("--skip-smoke", action="store_true", help="Ne pas lancer TestClient")
    args = parser.parse_args()
    if not (ROOT / "sillage_api.py").is_file():
        raise SystemExit("Placer ce script à la racine de sillage-smart-ia")
    OUT.mkdir(exist_ok=True)
    missing = [p for p in CORE if not (ROOT / p).is_file()]
    try:
        assets = default_assets()
        asset_error = None
    except Exception as exc:
        assets, asset_error = [], f"{type(exc).__name__}: {exc}"
    registry = register_assets()
    catalog = inspect_catalog()
    report = {
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "repo_root": str(ROOT),
        "required_code_files_missing": missing,
        "agent1_runtime_artifacts": assets,
        "agent1_asset_audit_error": asset_error,
        "catalog": catalog,
        "asset_review": registry,
        "m1_detector_implementation": "NOT_VERIFIED: detector M1 must be separately identified; agent1 consumes M1 exports",
        "public_release_status": "NOT_APPROVED_BY_AUTOMATED_AUDIT",
        "limits": [
            "A successful multi-agent demo does not validate frozen /v1/agent1/run.",
            "The M5 catalog and vector database are local/generated; plan reproducible builds.",
            "Document citations validate IDs/dates only, not every proposition.",
            "Public redistribution rights must be reviewed manually per file.",
            "The daily collector ingests provided exports; it does not fetch GT itself.",
        ],
    }
    if not args.skip_tests:
        suite = [p for p in PYTEST_DIRS if (ROOT / p).is_dir()]
        if suite:
            env = dict(os.environ)
            env["SILLAGE_M5_RETRIEVAL"] = "lexical"
            env.pop("SILLAGE_M5_REQUIRE_VECTOR", None)
            report["unit_tests"] = test_process(
                "ALL_TESTS", [sys.executable, "-m", "pytest", *suite, "-q"], env=env,
                timeout=900)
        else:
            report["unit_tests"] = {"status": "NOT_RUN", "reason": "No suite found"}
    if not args.skip_smoke:
        env = dict(os.environ)
        env["SILLAGE_M5_RETRIEVAL"] = "lexical"
        env.pop("SILLAGE_M5_REQUIRE_VECTOR", None)
        report["api_smoke"] = test_process(
            "API_SMOKE", [sys.executable, "-c", SMOKE_CODE], env=env, timeout=240)

    report["agent1_full_runtime_ready"] = (
        not asset_error and len(assets) == 9
        and all(a["exists"] and a["relative_path"] is not None
                and a["integrity"] in ("MATCH", "PRESENCE_ONLY") for a in assets)
        and not missing
    )
    (OUT / "FINAL_RELEASE_GATE.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = ["# SILLAGE Smart IA — Audit de livraison", "",
             f"Généré le : {report['generated_at_utc']}", "",
             "## Modules requis", "",
             f"- Manquants : {missing or 'aucun parmi les fichiers contrôlés'}", "",
             "## Runtime gelé Agent 1 — 9 artefacts", "",
             "| Artefact | Présent | Intégrité | Taille (Mio) |",
             "|---|---|---|---:|"]
    for a in assets:
        size = f"{a['bytes']/1048576:.2f}" if a["bytes"] is not None else "—"
        lines.append(f"| `{a['name']}` | {'oui' if a['exists'] else 'NON'} | {a['integrity']} | {size} |")
    if asset_error:
        lines.append(f"\nErreur audit : `{asset_error}`")
    lines += ["", f"**Runtime gelé prêt (contrôle des fichiers) : {report['agent1_full_runtime_ready']}**",
              "", "Même si prêt : exécuter `/v1/agent1/run` sur les vrais événements M1 avant validation métier.",
              "", "## Agent 3 — catalogue local", "",
              f"```json\n{json.dumps(catalog,ensure_ascii=False,indent=2)}\n```", "",
              "## Tests", ""]
    for name in ("unit_tests", "api_smoke"):
        if name in report:
            x = report[name]
            lines += [f"### {name}: {x['status']}", "", f"Log : `{x.get('log','—')}`", "",
                      "```text", x.get("tail", ""), "```", ""]
    lines += ["## Publication GitHub", "",
              f"- Éléments à examiner : **{registry['count']}**",
              f"- Registre : `{registry.get('register','non trouvé')}`",
              "- Ne PAS faire `git add -f` sur les données avant validation des droits.",
              "- `.gitignore` exclut volontairement beaucoup de CSV, modèles et bases locales : un push du code seul n'est pas une release autonome.",
              "", "## Vérification du code M1", "",
              "L'Agent 1 consomme les exports de détection M1. La présence de l'algorithme de détection M1 complet n'est pas démontrée par les tests de l'orchestrateur.",
              "", "## Décision", "",
              "**Non publiable automatiquement.** Les tests, les empreintes des modèles, l'acquisition M1 et les droits des données doivent être validés.", ""]
    if registry.get("duplicates"):
        lines += ["## Fichiers identiques (SHA-256)", ""]
        for group in registry["duplicates"]:
            lines += ["- " + " ; ".join(f"`{p}`" for p in group)]
    (OUT / "FINAL_RELEASE_GATE.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n=== AUDIT RELEASE SMART ===")
    print("Fichiers fondamentaux manquants:", missing)
    print("Agent1 runtime 9 artefacts:", [(a["name"], a["integrity"]) for a in assets])
    print("Agent1 prêt fichiers + empreintes:", report["agent1_full_runtime_ready"])
    print("Catalogue M5:", catalog.get("counts", catalog.get("note", catalog.get("error"))))
    print("Assets publication en attente de revue:", registry["count"])
    for name in ("unit_tests", "api_smoke"):
        if name in report:
            print(name, ":", report[name]["status"], "=>", report[name].get("log"))
    print("RAPPORT:", OUT / "FINAL_RELEASE_GATE.md")
    print("REGISTRE:", OUT / "PUBLICATION_ASSET_REGISTER.csv")
    print("AUCUNE ACTION GIT EFFECTUÉE")


if __name__ == "__main__":
    main()
