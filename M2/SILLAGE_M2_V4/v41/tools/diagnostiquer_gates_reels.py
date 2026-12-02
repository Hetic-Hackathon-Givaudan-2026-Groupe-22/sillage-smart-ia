#!/usr/bin/env python3
"""SILLAGE M2 V4.1: diagnostic interne des décisions opérationnelles.

Lecture seule des résultats d'un run existant, sans réentraînement et sans ouvrir la
réserve synthétique de 200 concepts. Attention: données du TEST réel à garder
hors des fichiers d'annotation aveugle.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT = Path(__file__).resolve().parents[2]
# __file__ = <V4>/v41/tools/diagnostiquer_gates_reels.py
V41 = PROJECT / "v41"
EXPL = "CLASSIFICATION_EXPLOITABLE_SOUS_RESERVE_VALIDATION_METIER"


def percentile_summary(s):
    z = pd.to_numeric(s, errors="coerce").dropna()
    return {"n": int(len(z)), "min": round(float(z.min()), 5) if len(z) else None,
            "p25": round(float(z.quantile(.25)), 5) if len(z) else None,
            "median": round(float(z.median()), 5) if len(z) else None,
            "p75": round(float(z.quantile(.75)), 5) if len(z) else None,
            "max": round(float(z.max()), 5) if len(z) else None}


def qa_causes(df):
    flags = {
        "TRES_FAIBLE_SIGNAL_ET_ZEROS_GE95": (df.frac_zeros >= .95) & (df.median_peak_index < 15),
        "AMPLITUDE_TRES_FAIBLE_ET_PIC_FAIBLE": (df.median_dynamic_range < 4) & (df.median_peak_index < 15),
        "UN_SEUL_PAYS": df.n_countries < 2,
        "SIGNAL_PARCIEL_ZEROS": (df.frac_zeros >= .75) & (df.median_dynamic_range < 15),
        "MOINS_3_PAYS": df.n_countries < 3,
    }
    result=[]
    for i in df.index:
        reasons=[k for k, v in flags.items() if bool(v.loc[i])]
        result.append(";".join(reasons) if reasons else "AUCUNE_REGLE_QA_ACTIVEE")
    return result


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--run-id",default="v41_dev_001")
    cli.add_argument("--output", type=Path, default=None,
                     help="Dossier NON EXISTANT où écrire les résultats")
    args=cli.parse_args()
    run=V41/"runs"/args.run_id
    test_file=run/"03_test_reel_23"/"predictions_sans_labels.csv"
    dev_file=run/"02_developpement_synth_400"/"predictions_developpement.csv"
    hist_file=run/"04_validation_historique_30"/"comparaison_labels_historiques.csv"
    report_file=run/"rapport_v41.json"
    for p in (test_file,dev_file,hist_file,report_file):
        if not p.is_file():
            raise FileNotFoundError(p)
    real=pd.read_csv(test_file,encoding="utf-8-sig")
    dev=pd.read_csv(dev_file,encoding="utf-8-sig")
    hist=pd.read_csv(hist_file,encoding="utf-8-sig")
    report=json.loads(report_file.read_text(encoding="utf-8"))
    threshold=float(report["threshold"]["threshold"])
    if real.topic_id.nunique()!=23 or real.topic_id.duplicated().any():
        raise ValueError("La liste des 23 concepts TEST est incomplète ou dupliquée")
    needed={"topic_id","classification","decision_status","qa_signal","operational_gate",
            "risque_ambiguite_synthetique_non_calibre","frac_zeros","median_peak_index",
            "median_dynamic_range","n_countries","distance_seuil_binaire","ambiguite_detectee"}
    for name,d in (("reel",real),("developpement",dev)):
        if missing:=needed-set(d.columns):
            raise ValueError(f"Colonnes manquantes {name}: {sorted(missing)}")
    if not {"label","oof_ambiguite_synthetique"}.issubset(dev.columns):
        raise ValueError("Indicateurs OOF du développement absents")
    real["declencheur_qa"] = qa_causes(real)
    real["controle_ambiguite"] = real["risque_ambiguite_synthetique_non_calibre"].ge(threshold)
    real["controle_modele"] = real.decision_status.eq("A_REVOIR") & real.distance_seuil_binaire.le(.025)
    real["controle_qualite"] = real.qa_signal.ne("SIGNAL_ANALYSABLE")
    real["nb_controles_actifs"] = real[["controle_ambiguite","controle_modele","controle_qualite"]].sum(axis=1)
    # Conserver distinction entre vraie abstention qualité et simple revue prudente.
    cols=["topic_id","classification","operational_gate","qa_signal","declencheur_qa",
          "risque_ambiguite_synthetique_non_calibre","controle_ambiguite","controle_modele",
          "controle_qualite","nb_controles_actifs","frac_zeros","frac_recent_zeros",
          "median_peak_index","median_dynamic_range","n_countries","median_12m_mean",
          "median_seasonal_eta","market_direction_mix","spread_market_recent_ratio",
          "score_orientation_non_calibre","distance_seuil_binaire","decision_status"]
    cols=[c for c in cols if c in real.columns]
    compact=real[cols].sort_values(["operational_gate","risque_ambiguite_synthetique_non_calibre"],ascending=[True,False])
    hist_error=hist.loc[hist.classification.ne(hist.reference_label),
                        [c for c in ["topic_id","reference_label","classification","qa_signal","operational_gate","risque_ambiguite_synthetique_non_calibre"] if c in hist.columns]]
    real_gates={str(k):int(v) for k,v in real.operational_gate.value_counts().items()}
    dev_gates={str(k):int(v) for k,v in dev.operational_gate.value_counts().items()}
    real_review=real[real.operational_gate.eq("REVUE_AMBIGUITE")]
    ambiguous_dev=dev[dev.label.eq("indetermine")]
    clear_dev=dev[dev.label.isin(["buzz","tendance"])]
    observed={
        "status":"DIAGNOSTIC_INTERNE_SANS_REENTRAINEMENT",
        "run_id":args.run_id,
        "risk_threshold_non_calibrated":threshold,
        "n_real_test_topics":len(real),
        "operational_gates_real":real_gates,
        "real_accepted_count":int(real.operational_gate.eq(EXPL).sum()),
        "real_accepted_rate":round(float(real.operational_gate.eq(EXPL).mean()),4),
        "real_ambiguity_detector_trigger_count":int(real.controle_ambiguite.sum()),
        "real_revue_ambiguite_trigger_count":int(real_review.controle_ambiguite.sum()),
        "real_qa_abstention":int(real.operational_gate.eq("ABSTENTION_QUALITE").sum()),
        "real_qa_review":int(real.operational_gate.eq("REVUE_QUALITE").sum()),
        "risk_distribution_real_fullfit_model":percentile_summary(real.risque_ambiguite_synthetique_non_calibre),
        "risk_distribution_synth_dev_oof":percentile_summary(dev.oof_ambiguite_synthetique),
        "dev_gates_fullfit":dev_gates,
        "risk_distribution_synth_dev_clear_oof":percentile_summary(clear_dev.oof_ambiguite_synthetique),
        "risk_distribution_synth_dev_indeterminate_oof":percentile_summary(ambiguous_dev.oof_ambiguite_synthetique),
        "historical_disagreements":len(hist_error),
        "limitations":[
            "Les données réelles TEST ne possèdent pas de labels métier indépendants : aucun FP/FN ne peut être déduit des revues ou abstentions.",
            "Le score du détecteur est entraîné sur données synthétiques, pas une probabilité validée sur les vrais marchés.",
            "Les scores OOF synthétiques et full-fit sur les cas réels ne sont pas strictement comparables.",
            "Le seuil 0.425 a été sélectionné sur les données DEV synthétiques; ne pas le régler sur les 23 TEST.",
            "Ne jamais diffuser ce diagnostic aux deux annotateurs du TEST aveugle.",
        ],
    }
    output=args.output or (V41/"audits"/("diagnostic_gates_"+args.run_id))
    if output.exists():
        raise FileExistsError(f"Refus d'écraser: {output}")
    output.mkdir(parents=True,exist_ok=False)
    compact.to_csv(output/"23_decisions_causes_INTERNE.csv",index=False,encoding="utf-8-sig")
    hist_error.to_csv(output/"desaccords_historiques_INTERNE.csv",index=False,encoding="utf-8-sig")
    (output/"rapport_gates_interne.json").write_text(json.dumps(observed,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({"output":str(output),**{k:observed[k] for k in (
        "n_real_test_topics","operational_gates_real","real_accepted_rate",
        "real_ambiguity_detector_trigger_count","real_qa_abstention",
        "risk_distribution_real_fullfit_model","risk_distribution_synth_dev_clear_oof",
        "historical_disagreements")}},ensure_ascii=False,indent=2))
    print("\n=== REAL TEST: causes exactes ===")
    print(compact[["topic_id","operational_gate","declencheur_qa",
                   "risque_ambiguite_synthetique_non_calibre","controle_ambiguite","controle_modele"]].to_string(index=False))

if __name__=="__main__":
    main()
