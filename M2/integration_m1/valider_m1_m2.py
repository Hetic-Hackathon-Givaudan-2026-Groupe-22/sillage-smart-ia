#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Diagnostic d'integration M1 (signaux Google Trends) -> M2 V4.3 fige.
Aucun entrainement, aucun reajustement de parametres; ne mesure aucune accuracy.
Usage depuis la racine du depot sillage-ia:
  py -3.12 M2/integration_m1/valider_m1_m2.py --run-id m1_p0_001
  py -3.12 M2/integration_m1/valider_m1_m2.py --m1 path/to/signals.csv --run-id m1_full_001
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

import pandas as pd

HERE = Path(__file__).resolve().parent
M2 = HERE.parent
CORE = M2 / "SILLAGE_M2_V4"
DEFAULT_M1 = HERE / "m1_p0_4_signaux_reels_extrait.csv"
DEFAULT_GT = M2 / "data" / "collecte_gt150" / "GT150_TECH_20261201T115640Z" / "csv" / "02_M3_M4_SERIES_94MOIS_TECH_PASS.csv"
DEFAULT_MODEL = CORE / "v43" / "runs" / "v43_dev_001" / "01_models" / "modele_v43.joblib"
EXPECTED_MODEL_SHA = "5332338396a67789fabc31125d547060b19f403976eb40aae96f277f85653f04"
CLEAR = "CLASSIFICATION_EXPLOITABLE_SOUS_RESERVE_VALIDATION_METIER"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def truth(s: pd.Series) -> pd.Series:
    return s.astype(str).str.strip().str.lower().isin(("true", "1", "yes", "oui"))


def read_m1(path: Path) -> tuple[pd.DataFrame, dict]:
    signals = pd.read_csv(path, encoding="utf-8-sig", low_memory=False)
    rename = {"ingredient": "topic_id", "country": "country_iso2", "date": "event_date"}
    for old, new in rename.items():
        if old in signals and new not in signals:
            signals = signals.rename(columns={old: new})
    needed = {"topic_id", "country_iso2", "event_date"}
    missing = needed - set(signals.columns)
    if missing:
        raise ValueError(f"Sortie M1 incompatible : colonnes absentes {sorted(missing)}")
    if "is_synthetic" not in signals:
        raise ValueError("M1: is_synthetic obligatoire pour prouver qu'il s'agit de donnees reelles")
    if truth(signals["is_synthetic"]).any():
        raise ValueError("M1 contient des lignes synthetiques : refus")
    if "source" in signals.columns:
        ok = signals.source.astype(str).str.lower().str.contains("google_trends|google trends", regex=True)
        n_other_sources = int((~ok).sum())
        signals = signals.loc[ok].copy()
    else:
        n_other_sources = 0
    if "is_new_emergence" in signals:
        signals = signals.loc[truth(signals["is_new_emergence"])].copy()
    if signals.empty:
        raise ValueError("M1 : aucune detection GT reelle apres filtrage")
    signals["topic_id"] = signals.topic_id.astype(str).str.strip()
    signals["country_iso2"] = signals.country_iso2.astype(str).str.strip().str.upper()
    signals["event_date"] = pd.to_datetime(signals.event_date, errors="raise")
    if signals.topic_id.eq("").any() or signals.country_iso2.eq("").any():
        raise ValueError("Identifiant M1 vide")
    if not signals.event_date.dt.day.eq(1).all():
        raise ValueError("M1 et GT150 doivent avoir des evenements mensuels (jour 01)")
    # Derniere alerte par concept. Les anciens evenements sont conserves dans le CSV de provenance.
    latest = signals.groupby("topic_id", as_index=False).agg(
        as_of=("event_date", "max"),
        n_signals_m1=("event_date", "size"),
        n_countries_alerted=("country_iso2", "nunique"),
    )
    return latest, {"n_events_filtered": len(signals), "n_topics_m1": len(latest),
                    "n_events_non_gt_ignored": n_other_sources, "source_sha256": sha256(path)}


def read_gt(path: Path) -> pd.DataFrame:
    gt = pd.read_csv(path, encoding="utf-8-sig", low_memory=False)
    missing = {"topic_id", "country_iso2", "period_start", "value"} - set(gt)
    if missing:
        raise ValueError(f"GT150: colonnes obligatoires absentes {sorted(missing)}")
    if "is_synthetic" not in gt or not gt.is_synthetic.astype(str).str.lower().eq("false").all():
        raise ValueError("GT150 doit etre strictement reel, is_synthetic=False")
    if "data_status" in gt and not gt.data_status.eq("TECHNICAL_PASS_NOT_BUSINESS_VALIDATED").all():
        raise ValueError("GT150: seules observations TECH_PASS attendues")
    gt["topic_id"] = gt.topic_id.astype(str).str.strip()
    gt["country_iso2"] = gt.country_iso2.astype(str).str.strip().str.upper()
    gt["period_start"] = pd.to_datetime(gt.period_start, errors="raise")
    if gt.duplicated(["topic_id", "country_iso2", "period_start"]).any():
        raise ValueError("GT150: doublons topic/pays/mois")
    return gt


def prepare_input(m1: pd.DataFrame, gt: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    present = set(gt.topic_id.unique())
    report = m1.copy()
    report["found_gt150"] = report.topic_id.isin(present)
    report["gt150_months_available"] = report.apply(
        lambda r: int(((gt.topic_id == r.topic_id) & (gt.period_start <= r.as_of)).sum()), axis=1
    )
    filtered = []
    for t in report.itertuples(index=False):
        if not t.found_gt150:
            continue
        history = gt.loc[(gt.topic_id == t.topic_id) & (gt.period_start <= t.as_of)].copy()
        if history.empty:
            continue
        history["as_of_m1"] = t.as_of.strftime("%Y-%m")
        filtered.append(history)
    if not filtered:
        return pd.DataFrame(columns=gt.columns.tolist() + ["as_of_m1"]), report
    combined = pd.concat(filtered, ignore_index=True)
    if (combined.period_start > pd.to_datetime(combined.as_of_m1)).any():
        raise AssertionError("Fuite temporelle dans la construction des entrees")
    return combined, report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--m1", type=Path, default=DEFAULT_M1, help="CSV signaux reels M1 (GT)")
    parser.add_argument("--gt150", type=Path, default=DEFAULT_GT)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--run-id", type=str, default="m1_p0_001")
    parser.add_argument("--prepare-only", action="store_true", help="Test du raccordement sans modele")
    args = parser.parse_args()

    sys.path.insert(0, str(CORE / "v43"))
    import run_v43 as v43  # Import des fonctions existantes; aucun fit n'est appele
    run = HERE / "runs" / v43.v41.valid_id(args.run_id)
    if run.exists():
        raise FileExistsError(f"Ne pas ecraser un test precedent : {run}")
    for path in (args.m1, args.gt150):
        if not path.is_file():
            raise FileNotFoundError(f"Fichier absent : {path}")
    if not args.prepare_only:
        if not args.model.is_file():
            raise FileNotFoundError(f"Modele M2 absent : {args.model}")
        actual_sha = sha256(args.model)
        if actual_sha != EXPECTED_MODEL_SHA:
            raise ValueError("Le SHA-256 du modele ne correspond pas a V4.3 gelee")

    latest, meta = read_m1(args.m1)
    gt = read_gt(args.gt150)
    rows, mapping = prepare_input(latest, gt)
    if rows.empty:
        raise ValueError("Aucun concept M1 n'a d'historique GT150 a sa date de detection")

    # Infere directement via l'API interne V4.3: aucune creation ni ajustement de modele.
    if args.prepare_only:
        pred = pd.DataFrame(columns=["topic_id", "classification", "operational_gate"])
        audit = pd.DataFrame()
    else:
        # Le modele .joblib local est un artefact du projet : ne charger que des modeles de confiance.
        model = __import__("joblib").load(args.model)
        if model.get("model_version") != v43.MODEL_VERSION:
            raise ValueError("Version du modele incompatible")
        pred, audit = v43.predict_topics(model["classifier"], model["ambiguity_detector"],
                                         model["ambiguity_threshold"], rows)
        if set(pred.topic_id) != set(rows.topic_id):
            raise AssertionError("Une entree M2 n'a pas recu de statut")
    merged = mapping.merge(pred[["topic_id", "classification", "operational_gate", "qa_signal", "as_of_month"]],
                           on="topic_id", how="left", validate="one_to_one") if not pred.empty else mapping
    merged["pipeline_status"] = merged.apply(
        lambda r: ("M1_SANS_GT150" if not r.found_gt150 else
                   "M1_GT150_SANS_HISTORIQUE" if r.gt150_months_available == 0 else
                   "PREPARE_SANS_INFERENCE" if args.prepare_only else
                   "M2_TRAITE"), axis=1)
    gate_counts = {} if pred.empty else {str(k): int(v) for k,v in pred.operational_gate.value_counts().items()}
    report = {
        "status": "PREPARATION_M1_M2_COMPLETE" if args.prepare_only else "VALIDATION_TECHNIQUE_M1_M2_SANS_FIT",
        "n_m1_topics": int(len(latest)), "n_m1_signals_filtered": meta["n_events_filtered"],
        "n_topics_matched_gt150": int(mapping.found_gt150.sum()),
        "n_topics_predicted": int(len(pred)), "n_predictions_exploitables": int(gate_counts.get(CLEAR, 0)),
        "gates": gate_counts,
        "model_sha256": None if args.prepare_only else EXPECTED_MODEL_SHA,
        "m1_source_sha256": meta["source_sha256"], "gt150_sha256": sha256(args.gt150),
        "no_refit": True, "future_gt_rows_in_input": 0,
        "m1_input_scope": "Lot P0 historique extrait" if args.m1.resolve() == DEFAULT_M1.resolve() else "Fichier M1 fourni",
        "accuracy_reelle": None,
        "limites": [
            "Test d'integration uniquement, pas de labels independants pour calculer l'accuracy.",
            "M2 a ete entraine sur les series globales jusqu'en 2026-10 : ce test retrospectif n'est pas une validation prospective.",
            "Normalisation Google Trends potentiellement retrospective.",
            "Le P0 historique n'est pas la sortie M1 complete sur 147 concepts."
        ],
        "created_utc": datetime.now(timezone.utc).isoformat(),
    }
    run.mkdir(parents=True, exist_ok=False)
    mapping.to_csv(run / "correspondances_m1_gt150.csv", index=False, encoding="utf-8-sig")
    merged.to_csv(run / "statuts_par_concept.csv", index=False, encoding="utf-8-sig")
    rows.to_csv(run / "entree_m2_coupee_a_date_m1.csv", index=False, encoding="utf-8-sig")
    if not pred.empty:
        pred.to_csv(run / "predictions_m2_sur_m1.csv", index=False, encoding="utf-8-sig")
    if not audit.empty:
        audit.to_csv(run / "audit_m2.csv", index=False, encoding="utf-8-sig")
    (run / "rapport.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({**report, "run": str(run)}, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
