#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SILLAGE M2 V4.3: gel et evaluation reservee 200 SANS refit.

Usage depuis ~/Projects/Givaudan:
  py -3.12 SILLAGE_M2_V4/v43/evaluation_finale/test_final_v43.py freeze --run-id v43_dev_001
  py -3.12 SILLAGE_M2_V4/v43/evaluation_finale/test_final_v43.py evaluate --run-id v43_dev_001 --confirm-open-reserve

Les 80 anciens labels 'indetermine' de la reserve ne sont PAS une
verite terrain de l'incertitude future au sens de V4.3. Ce sont des
cas de diagnostic, pas le denominateur du rappel d'incertitude.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_recall_fscore_support

THIS = Path(__file__).resolve().parent
V43 = THIS.parent
V4 = V43.parent
sys.path.insert(0, str(V43))
import run_v43 as v43

CLASS_ORDER = ['buzz', 'tendance']
CLEAR = v43.CLEAR
SYN = v43.v41.SYN


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open('rb') as src:
        for block in iter(lambda: src.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def read_json(path: Path) -> dict:
    if not path.is_file():
        raise FileNotFoundError(path)
    return json.loads(path.read_text(encoding='utf-8'))


def write_json_once(path: Path, obj: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as f:
        json.dump(obj, f, indent=2, ensure_ascii=False, allow_nan=False)


def write_csv_once(path: Path, df: pd.DataFrame) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8-sig', newline='') as f:
        df.to_csv(f, index=False)


def run_info(run_id: str):
    rid = v43.v41.valid_id(run_id)
    model, model_path = v43.load_model(rid)
    run = v43.RUNS / rid
    report = read_json(run / 'rapport_developpement_v43.json')
    if report.get('status') != 'V43_DEV_COMPLETE_RESERVE_NON_LUE':
        raise ValueError('Run V4.3 non termine ou type de run incorrect')
    if report.get('goals_dev_passed') is not True:
        raise ValueError('Objectifs DEV non atteints, ouverture reserve non recommandee')
    if report.get('model_sha256') != digest(model_path):
        raise ValueError('Artefact different de celui du rapport de developpement')
    if model.get('code_sha256') != digest(V43 / 'run_v43.py'):
        raise ValueError('Code run_v43.py different du code ayant entraine le modele')
    if model.get('train_real_sha256') is None or model.get('trained_k2_on_real_only') is not True:
        raise ValueError('Provenance du train K=2 incomplete')
    if not (run / '04_audit_reel_23_et_historique_30' / 'rapport_reel.json').is_file():
        raise ValueError('Faire audit-real avant le gel final')
    audit = read_json(run / '04_audit_reel_23_et_historique_30' / 'rapport_reel.json')
    if audit.get('source_model_sha256') != digest(model_path):
        raise ValueError('Audit reel non rattache au modele courant')
    # Controle des splits originaux au niveau topic, sans lire les labels de reserve.
    v43.v41.legacy.verify_topic_disjoint()
    manifest_path = SYN / 'manifest_sha256.json'
    if not manifest_path.is_file():
        raise FileNotFoundError(manifest_path)
    return rid, run, model, model_path, manifest_path


def freeze(run_id: str) -> None:
    rid, run, model, model_path, manifest_path = run_info(run_id)
    dest = run / 'GEL_AVANT_RESERVE_V43.json'
    if dest.exists():
        raise FileExistsError('Candidat deja gele; ne pas ecraser: ' + str(dest))
    frozen = {
        'status': 'V43_FROZEN_BEFORE_RESERVED_TEST',
        'run_id': rid,
        'model_sha256': digest(model_path),
        'model_version': model['model_version'],
        'ambiguity_threshold': float(model['ambiguity_threshold']),
        'training_code_sha256': digest(V43 / 'run_v43.py'),
        'evaluation_code_sha256': digest(Path(__file__)),
        'original_dataset_manifest_sha256': digest(manifest_path),
        'protocol_version': 'V43_RESERVE_120_BINAIRE_PLUS_80_DIAGNOSTIQUES_20261201',
        'n_expected_clear': 120,
        'n_expected_old_indeterminate_descriptive': 80,
        'retrain_allowed_after_opening_for_this_test': False,
        'reserved_files_opened_during_freeze': False,
        'note': ('Les 80 anciens indetermines sont saisonniers / locaux / faibles, '
                 'PAS des labels independants de veritable incertitude future.'),
        'frozen_at_utc': datetime.now(timezone.utc).isoformat(),
    }
    write_json_once(dest, frozen)
    print(json.dumps({
        'status': frozen['status'],
        'run_id': rid, 'model_sha256': frozen['model_sha256'],
        'model_threshold': frozen['ambiguity_threshold'],
        'reserved_files_opened': False,
        'next_step': 'evaluate --run-id '+rid+' --confirm-open-reserve'
    }, indent=2, ensure_ascii=False))


def validate_frozen(frozen: dict, model_path: Path, manifest_path: Path) -> None:
    checks = {
        'model_sha256': digest(model_path),
        'training_code_sha256': digest(V43 / 'run_v43.py'),
        'evaluation_code_sha256': digest(Path(__file__)),
        'original_dataset_manifest_sha256': digest(manifest_path),
    }
    if frozen.get('status') != 'V43_FROZEN_BEFORE_RESERVED_TEST':
        raise ValueError('Gel absent ou invalide')
    for key, actual in checks.items():
        if actual != frozen.get(key):
            raise ValueError(f'Changement depuis gel: {key}')


def verify_reserved_files(manifest_path: Path) -> tuple[Path, Path, Path]:
    manifest = read_json(manifest_path)
    series, labels, scenarios = v43.v41.synth_paths('reserve')
    for path in (series, labels, scenarios):
        rel = path.relative_to(SYN).as_posix()
        if rel not in manifest['files']:
            raise ValueError('Fichier reserve sans entree dans manifest: ' + rel)
        if not path.is_file() or digest(path) != manifest['files'][rel]['sha256']:
            raise ValueError('Integrite du fichier reserve invalide: ' + rel)
    return series, labels, scenarios


def evaluate(run_id: str, confirm: bool) -> None:
    if not confirm:
        raise ValueError('Ajouter --confirm-open-reserve pour ouverture unique du holdout')
    rid, run, model, model_path, manifest_path = run_info(run_id)
    out = run / '05_TEST_FINAL_RESERVE_SYNTH_200_V43'
    if out.exists():
        raise FileExistsError('Test deja ouvert ou dossier existant: ' + str(out))
    frozen = read_json(run / 'GEL_AVANT_RESERVE_V43.json')
    validate_frozen(frozen, model_path, manifest_path)
    # Aucune operation de fit/selection du seuil ci-dessous.
    series, labels_file, scenarios_file = verify_reserved_files(manifest_path)
    raw = v43.v41.read_series(series, synthetic=True)
    if raw.topic_id.nunique() != 200 or len(raw) != 78960:
        raise ValueError('Reserve attendue: 200 concepts / 78960 observations')
    if raw[['topic_id', 'country_iso2', 'date']].duplicated().any():
        raise ValueError('Doublons reserve')
    sizes = raw.groupby(['topic_id', 'country_iso2'], sort=False).size()
    if not sizes.eq(94).all():
        raise ValueError('Serie reserve incomplete: 94 mois requis')
    if raw.date.min().strftime('%Y-%m') != '2019-01' or raw.date.max().strftime('%Y-%m') != '2026-10':
        raise ValueError('Periode historique reserve inattendue')

    # Predictions AVANT ouverture des labels; les metadonnees/futurs ne sont pas un input.
    pred, _ = v43.predict_topics(model['classifier'], model['ambiguity_detector'],
                                  model['ambiguity_threshold'], raw)
    if pred.topic_id.nunique() != 200:
        raise ValueError('Prediction incomplete pour les 200 concepts')
    # On peut maintenant ouvrir les labels de la reserve, pour la PREMIERE FOIS.
    labels = pd.read_csv(labels_file, encoding='utf-8-sig', low_memory=False)
    if not {'topic_id', 'label'}.issubset(labels.columns):
        raise ValueError('Colonnes label manquantes')
    if len(labels) != 200 or labels.topic_id.duplicated().any():
        raise ValueError('Labels reserve non uniques')
    counts = labels.label.value_counts().to_dict()
    if counts != {'buzz': 60, 'tendance': 60, 'indetermine': 80}:
        raise ValueError('Etiquettes reserve differentes du protocole publie: ' + str(counts))
    scenarios = pd.read_csv(scenarios_file, encoding='utf-8-sig', low_memory=False)
    if 'scenario_family' not in scenarios.columns or scenarios.topic_id.duplicated().any():
        raise ValueError('Metadonnees scenario invalides')
    if not (set(pred.topic_id) == set(labels.topic_id) == set(scenarios.topic_id)):
        raise ValueError('Discordance des 200 topic_id')

    joined = pred.merge(labels[['topic_id', 'label']], on='topic_id', validate='one_to_one')
    joined = joined.merge(scenarios[['topic_id', 'scenario_family']],
                          on='topic_id', validate='one_to_one')
    clear = joined[joined.label.isin(CLASS_ORDER)].copy()
    legacy_amb = joined[joined.label.eq('indetermine')].copy()
    if len(clear) != 120 or len(legacy_amb) != 80:
        raise ValueError('Proportions claires / anciens indetermines invalides')

    # Classification binaire des cas definis par le generateur.
    cm = confusion_matrix(clear.label, clear.classification, labels=CLASS_ORDER)
    pp, rr, ff, support = precision_recall_fscore_support(
        clear.label, clear.classification, labels=CLASS_ORDER, zero_division=0)
    f1 = float(f1_score(clear.label, clear.classification, labels=CLASS_ORDER,
                        average='macro', zero_division=0))
    trend_recall = float(cm[1, 1] / cm[1].sum()) if cm[1].sum() else None
    acc = float(accuracy_score(clear.label, clear.classification))
    fp = int(cm[0, 1]); fn = int(cm[1, 0])
    clear['classification_correcte_vs_generateur'] = clear.classification.eq(clear.label)
    clear['non_exploitable_operational_gate'] = clear.operational_gate.ne(CLEAR)
    legacy_amb['label_indetermine_ancien_NON_VERITE_FUTURE'] = legacy_amb['label']
    clear_reviews = int(clear.non_exploitable_operational_gate.sum())
    clear_review_rate = float(clear.non_exploitable_operational_gate.mean())
    false_safe = joined.qa_signal.eq('ABSTENTION_QUALITE') & joined.operational_gate.eq(CLEAR)
    false_safe_n = int(false_safe.sum())
    acc_clear_gate = clear.loc[clear.operational_gate.eq(CLEAR)]
    accepted_correct = (int(acc_clear_gate.classification.eq(acc_clear_gate.label).sum())
                        if len(acc_clear_gate) else 0)

    per_class = pd.DataFrame({
        'classe': CLASS_ORDER,
        'precision': pp, 'rappel': rr, 'f1': ff, 'n': support,
    })
    by_family = []
    for family, frame in joined.groupby('scenario_family', sort=True):
        valid = frame.label.isin(CLASS_ORDER)
        by_family.append({
            'famille': family, 'n': int(len(frame)),
            'n_buzz_gen': int(frame.label.eq('buzz').sum()),
            'n_tendance_gen': int(frame.label.eq('tendance').sum()),
            'n_ancien_indetermine': int(frame.label.eq('indetermine').sum()),
            'n_exploitables': int(frame.operational_gate.eq(CLEAR).sum()),
            'n_revues': int(frame.operational_gate.ne(CLEAR).sum()),
            'accuracy_sur_clairs_uniquement': (
                float(frame.loc[valid, 'classification'].eq(frame.loc[valid, 'label']).mean())
                if bool(valid.any()) else None),
        })
    goals = {
        'f1_macro_synth_120_ge_095': f1 >= .95,
        'rappel_tendance_synth_60_ge_095': trend_recall is not None and trend_recall >= .95,
        'revue_non_exploitation_sur_120_clairs_le_020': clear_review_rate <= .20,
        'aucune_qa_abstention_exploitable': false_safe_n == 0,
        'aucun_chevauchement_reel_train_test_validation': True,
        'reconnaissance_vraie_incertitude_future_ge_080': None,
    }
    report = {
        'status': 'TEST_FINAL_SYNTHETIQUE_V43_TERMINE',
        'run_id': rid, 'model_sha256': digest(model_path),
        'test_source_sha256': digest(series),
        'n_total': int(len(joined)), 'n_clear_label_generator': 120,
        'n_old_indeterminate_descriptive_only': 80,
        'class_order_true_rows_predicted_columns': CLASS_ORDER,
        'matrix_binary_120': cm.tolist(),
        'accuracy_synthetique_120': acc,
        'f1_macro_synthetique_120': f1,
        'rappel_tendance_synthetique_60': trend_recall,
        'false_negative_tendance': fn,
        'false_positive_tendance': fp,
        'revues_parmi_clairs_120': clear_reviews,
        'fraction_revue_parmi_clairs_120': clear_review_rate,
        'accuracy_parmi_exploitables_clairs': (
            accepted_correct / len(acc_clear_gate) if len(acc_clear_gate) else None),
        'n_clairs_exploitables': int(len(acc_clear_gate)),
        'gates_tous_200': {str(k): int(n) for k, n in joined.operational_gate.value_counts().items()},
        'gates_80_anciens_indetermines': {
            str(k): int(n) for k, n in legacy_amb.operational_gate.value_counts().items()},
        'qa_abstention_incorrectement_exploitable': false_safe_n,
        'par_classe': per_class.to_dict(orient='records'),
        'objectifs_final': goals,
        'tous_les_objectifs_testables_sur_ce_holdout_atteints': bool(
            all(v for v in goals.values() if v is not None)),
        'six_objectifs_totalement_valides': False,
        'non_evaluable_sur_cette_reserve': (
            'La reserve originale de 80 indetermine est composee de saisonnalite, '
            'divergences geographiques et signaux faibles; ce ne sont pas des '
            'labels de vraie incertitude temporelle. Le rappel reel de '
            'l incertitude future n est pas evaluable ici.'),
        'interpretation': ('TEST SYNTHETIQUE HORS OPTIMISATION, non performance '
                           'commerciale sur vrais concepts alimentaires. '
                           'Les 23 concepts TEST reels ne disposent pas de labels independants.'),
        'aucun_refit': True, 'reserve_lue_apres_gel': True,
        'date_utc': datetime.now(timezone.utc).isoformat(),
    }

    # Ne rien ecraser. Les fichiers sources et le modele restent immuables.
    out.mkdir(parents=True, exist_ok=False)
    write_csv_once(out / 'predictions_et_labels_120_clairs.csv', clear)
    write_csv_once(out / '80_anciens_indetermines_diagnostic_NON_GT.csv', legacy_amb)
    write_csv_once(out / 'matrice_confusion_120.csv', pd.DataFrame(
        cm, index=['vrai_buzz', 'vrai_tendance'],
        columns=['predit_buzz', 'predit_tendance']))
    write_csv_once(out / 'metriques_par_classe.csv', per_class)
    write_csv_once(out / 'erreurs_binaires_120.csv',
                   clear.loc[~clear.classification_correcte_vs_generateur].copy())
    write_csv_once(out / 'rapport_par_famille.csv', pd.DataFrame(by_family))
    write_json_once(out / 'rapport_FINAL_SYNTH_V43.json', report)
    print(json.dumps({
        'status': report['status'], 'run_id': rid,
        'matrix_binary_120': report['matrix_binary_120'],
        'accuracy_synthetique_120': acc,
        'f1_macro_synthetique_120': f1,
        'rappel_tendance_synthetique_60': trend_recall,
        'false_negative_tendance': fn, 'false_positive_tendance': fp,
        'n_clairs_exploitables': int(len(acc_clear_gate)),
        'fraction_revue_parmi_clairs_120': clear_review_rate,
        'gates_80_anciens_indetermines': report['gates_80_anciens_indetermines'],
        'objectifs_final': goals,
        'six_objectifs_totalement_valides': False,
        'output': str(out),
        'warning': 'Les 80 anciens indetermines ne mesurent pas la vraie incertitude future.'
    }, indent=2, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('freeze', help='Verrouiller modèle/code/manifeste sans ouvrir réserve')
    p.add_argument('--run-id', required=True)
    p = sub.add_parser('evaluate', help='Test réservé après gel, une seule fois')
    p.add_argument('--run-id', required=True)
    p.add_argument('--confirm-open-reserve', action='store_true')
    args = parser.parse_args()
    if args.command == 'freeze':
        freeze(args.run_id)
    else:
        evaluate(args.run_id, args.confirm_open_reserve)


if __name__ == '__main__':
    main()
