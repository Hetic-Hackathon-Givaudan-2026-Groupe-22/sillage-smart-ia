#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SILLAGE M3 / final reserved TEST23. Two-stage, locked, no-refit evaluation.

Usage from sillage-ia root: see M3/test23_final/README.md.

preflight/freeze never extract TEST observations. predict uses only histories at each as-of,
produces no TEST labels. score reads future TEST targets after predicted CSV is sealed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
M3 = HERE.parents[1]
ROOT = M3.parent
PKG = HERE.parent
PROTOCOL = PKG / 'docs' / 'PROTOCOLE_VERROUILLE_TEST23.json'
DEFAULT_GT = ROOT / 'M2' / 'data' / 'collecte_gt150' / 'GT150_TECH_20261201T115640Z' / 'csv' / '02_M3_M4_SERIES_94MOIS_TECH_PASS.csv'
DEFAULT_INDEX = ROOT / 'M2' / 'SILLAGE_M2_V4' / 'data' / 'GT150_V32_FIGE' / '01_BASE_MAITRE' / 'INDEX_147_CONCEPTS_SPLITS_LABELS.csv'

MODEL_V1 = M3 / 'runs' / 'cnn_w24_v1' / 'cnn1d_multihorizon_w24_state_dict.pt'
MODEL_V2 = M3 / 'persistance_v2' / 'pretrained' / 'modele_persistence_6m_cnn_v2_state_dict.pt'
LOGISTIC_V2 = M3 / 'persistance_v2' / 'pretrained' / 'baseline_persistence_logistic_portable.json'
MODEL_V3 = M3 / 'optimisation_v3' / 'pretrained' / 'real_train94_oof_v3' / 'modele_v3.joblib'
V3_REPORT = M3 / 'optimisation_v3' / 'pretrained' / 'real_train94_oof_v3' / 'rapport_v3.json'
PHASE1 = M3 / 'runs' / 'phase1_gt150_w24_001'
V2_REPORT = M3 / 'persistance_v2' / 'pretrained' / 'rapport_validation_real.json'
V1_REPORT = M3 / 'runs' / 'cnn_w24_v1' / 'manifest_phase2_cnn.json'
# Stable implementation source hashes are included in freeze to prevent edits after pre-registration.
PINNED_FILES = {
    'gt150': DEFAULT_GT,
    'split_index': DEFAULT_INDEX,
    'phase1_manifest': PHASE1 / 'manifest_phase1.json',
    'train_npz': PHASE1 / 'train_w24.npz',
    'train_meta': PHASE1 / 'train_metadata.csv',
    'validation_npz': PHASE1 / 'validation_w24.npz',
    'validation_meta': PHASE1 / 'validation_metadata.csv',
    'v1_validation_reference': PKG / 'references' / 'cnn1d_v1_validation_reference_verified.csv',
    'v1_manifest_original': PKG / 'references' / 'cnn1d_v1_manifest_original_verified.json',
    'v1_model': MODEL_V1,
    'v2_model': MODEL_V2,
    'v2_logistic': LOGISTIC_V2,
    'v3_model': MODEL_V3,
    'v2_report': V2_REPORT,
    'v3_report': V3_REPORT,
    'v1_python': M3 / 'entrainer_cnn1d.py',
    'v2_python': M3 / 'persistance_v2' / 'src' / 'persistence_v2.py',
    'v3_python': M3 / 'optimisation_v3' / 'src' / 'optimiser_v3.py',
    'test23_python': Path(__file__).resolve(),
    'protocol': PROTOCOL,
}
EXPECTED_HASHES = {
    'gt150': 'c52ad6010a4854543a217005af00c1e66829b7e5e776245da76e1fa97d751c13',
    'split_index': '4c4145f04b22d9fb24b9f94e1df00ba85835c92105d023c5fc4095b174deb718',
    'phase1_manifest': '56ebda65e85e40ab8cabb29fa99a3d02e75f84b357ff736d635fa397acdf3c11',
    'train_npz': '23ea55d5889148fce82ec6ae4731ba90e290a85ffc74f7e11a9ecb7da67dde17',
    'train_meta': 'a6b0201161b70a9dea8a8e44106be3172c062b3eb66f7ed31a3abf8df3f5a9a0',
    'validation_npz': 'a209ebc2c37ab257d01193b07ad68825f17028324dce15fc49f9d38293f7bc0c',
    'validation_meta': '61ac80f5c09bcb86b1c54ab2f2d5a3a0bbd3f7b98c29f1c9758264174353af06',
    'v1_validation_reference': 'a530c5401e8d57507147763798c46354d59530a8ddefaf788dfe1d0e956931e8',
    'v1_manifest_original': 'c9d64566d425de54e932d168352c279c62cba33cc56906456f3df05e89625af5',
    'v1_model': 'bd9a366d7c7d7019b5d0ee25ba5e7071c0cddb649badc20684b9efd03e4bcf62',
    'v2_model': 'd4e635542997ed62359f230e7777f55ff4f5510a374b91bd42f99e93f5d2d721',
    'v2_logistic': 'df6477f61d1773105c37074fc1c4d5d9f5c20b69f5f829bfde4a0ce2fa6bda0c',
    'v3_model': 'fd195c540c5f88b601f6e1989f141fb046b6952ba7f04eae9113a1de5e4dbdd9',
}
EXPECTED_PHASE1 = {'train': {'n_windows': 53055, 'n_topics': 94},
                   'validation': {'n_windows': 3224, 'n_topics': 30}}


def require(condition: bool, message: str):
    if not condition:
        raise ValueError(f'STOP — {message}')


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()


def write_json(path: Path, obj: dict):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False), encoding='utf-8')


def new_dir(path: Path):
    require(not path.exists(), f'Dossier deja existant : {path}; refus d ecraser')
    path.mkdir(parents=True, exist_ok=False)


def files_hashes() -> dict:
    out = {}
    for key, file in PINNED_FILES.items():
        require(file.is_file(), f'Fichier obligatoire introuvable {key}: {file}')
        value = sha256(file)
        if key in EXPECTED_HASHES:
            require(value == EXPECTED_HASHES[key], f'SHA256 inattendu pour {key}: {value}')
        out[key] = value
    return out


def environment():
    import torch, sklearn, pandas
    require(sklearn.__version__ == '1.8.0', 'V3 a ete exporte en scikit-learn 1.8.0; ne pas charger sous une autre version')
    return {'python': sys.version.split()[0], 'python_platform': platform.platform(),
            'torch': torch.__version__, 'sklearn': sklearn.__version__,
            'pandas': pandas.__version__, 'numpy': np.__version__}


def validate_index_without_test_values(index_path: Path):
    idx = pd.read_csv(index_path, encoding='utf-8-sig', low_memory=False)
    require({'topic_id', 'split'} <= set(idx.columns), 'Index des partitions incomplet')
    require(not idx.topic_id.duplicated().any(), 'Concepts en doublon dans index')
    counts = idx['split'].value_counts().to_dict()
    require(counts == {'TRAIN_UNLABELED': 94, 'VALIDATION_HISTORICAL_LABELS': 30,
                       'TEST_UNLABELED': 23}, f'Partitions inattendues : {counts}')
    return counts


def phase1_no_test_proof():
    p = json.loads(PINNED_FILES['phase1_manifest'].read_text(encoding='utf-8'))
    require(p['status'] == 'M3_PHASE1_BUILD_COMPLETE_TEST_UNOPENED', 'Statut phase1')
    require(p['test_labels_exported'] is False and p['test_predictions_computed'] is False,
            'Phase1 semble avoir ouvert TEST')
    require(p['datasets']['train']['n_windows'] == 53055 and
            p['datasets']['validation']['n_windows'] == 3224, 'Tailles des jeux modifiees')
    require(p['source_index_sha256'] == EXPECTED_HASHES['split_index'], 'Source split changee')
    return {k: {'n_windows': p['datasets'][k]['n_windows'],
                'n_topics': p['datasets'][k]['n_topics']} for k in ('train', 'validation')}


def check_reports():
    r = json.loads(V3_REPORT.read_text(encoding='utf-8'))
    require(r['test_opened'] is False and r['model_sha256'] == EXPECTED_HASHES['v3_model'],
            'Rapport V3 ou modele incoherent')
    require(r['best_candidate_train_oof'] == 'HGB_15', 'Selection V3 changee')
    require(r['source_gt_sha256'] == EXPECTED_HASHES['gt150'], 'GT150 dans V3 modifie')
    v2 = json.loads(V2_REPORT.read_text(encoding='utf-8'))
    require(v2['test_opened'] is False and
            v2['selected_model_weights_sha256'] == EXPECTED_HASHES['v2_model'], 'Rapport V2 incompatible')
    return {'v3_model_name': r['best_candidate_train_oof'],
            'v3_thresholds_train_oof': r['gate_thresholds_train_only'],
            'v2_chosen_hyperparams': v2['chosen_hyperparams']}


def reproduce_v1_from_frozen_validation():
    """Independent TRAIN/VAL-only provenance check of V1; never reads TEST rows.

    The legacy repo CSV is NOT authoritative when it disagrees with the verified
    V1 model + original saved predictions + original V1 manifest. It is not
    modified; any mismatch is disclosed in the preflight diagnostics.
    """
    import torch
    sys.path.insert(0, str(M3))
    from entrainer_cnn1d import CNN1DMultiHorizon, predict as predict_v1

    with np.load(PINNED_FILES['validation_npz'], allow_pickle=False) as zz:
        X = zz['X']
        horizons = zz['horizons']
        targets = zz['y']
    md = pd.read_csv(PINNED_FILES['validation_meta'], encoding='utf-8-sig', low_memory=False)
    gold = pd.read_csv(PINNED_FILES['v1_validation_reference'], encoding='utf-8-sig', low_memory=False)
    require(len(md) == len(X) == len(gold) == 3224, 'Taille de VAL/V1 ref incorrecte')
    keys = ['topic_id', 'country_iso2', 'as_of_month', 'target_month', 'horizon_months']
    for key in keys:
        require(key in md.columns and key in gold.columns, 'Cle V1 manquante: '+key)
        require((md[key].astype(str).to_numpy() == gold[key].astype(str).to_numpy()).all(),
                f'V1 reference hors ordre ou mauvaises cles: {key}')
    require(np.array_equal(md.horizon_months.to_numpy(int), horizons), 'Horizon VAL incorrect')
    require(np.max(np.abs(gold.target_value.to_numpy(float) - targets*100.)) < 1e-4,
            'Verites VAL V1 reference differentes des sources reelles')
    cnn = CNN1DMultiHorizon()
    cnn.load_state_dict(torch.load(MODEL_V1, weights_only=True, map_location='cpu'))
    cnn.eval()
    predictions = predict_v1(cnn, torch.from_numpy(X).float(), torch.from_numpy(horizons).long())*100.
    err = np.abs(predictions-gold.cnn1d_prediction.to_numpy(float))
    require(np.isfinite(predictions).all(), 'Predictions V1 non finies')
    require(err.max() < 1e-3, f'V1 model ne reproduit pas sa ref: max={err.max():.6g}')
    manifest = json.loads(PINNED_FILES['v1_manifest_original'].read_text(encoding='utf-8'))
    require(manifest['model_state_dict_sha256'] == EXPECTED_HASHES['v1_model'],
            'Empreinte du modele V1 differente de son manifeste originel')
    expected_mae = {1:5.255016513348385, 3:7.052942530221997, 6:7.482638606761572}
    mae = {}
    for h in (1,3,6):
        subset = horizons == h
        mae[h] = float(np.mean(np.abs(predictions[subset] - targets[subset]*100)))
        require(abs(mae[h]-expected_mae[h]) < 1e-3,
                f'MAE V1 ne reproduit pas le rapport d entrainement a h={h}')
    legacy = M3 / 'resultats_phase2_cnn_w24' / 'predictions_validation.csv'
    audit = {'status':'V1_ORIGINAL_REFERENCE_REPRODUCED',
             'reference_sha256':sha256(PINNED_FILES['v1_validation_reference']),
             'model_sha256':sha256(MODEL_V1),
             'max_absolute_reference_difference':float(err.max()),
             'mae_by_horizon':{str(k):v for k,v in mae.items()},
             'legacy_csv_present':legacy.is_file(),
             'legacy_csv_not_modified':True,
             'legacy_csv_is_authoritative':False}
    if legacy.is_file():
        leg = pd.read_csv(legacy, encoding='utf-8-sig',low_memory=False)
        same_keys = (len(leg)==len(gold) and
            all(k in leg.columns and
                (leg[k].astype(str).to_numpy()==gold[k].astype(str).to_numpy()).all() for k in keys))
        audit['legacy_csv_sha256'] = sha256(legacy)
        audit['legacy_csv_rows_aligned'] = bool(same_keys)
        if same_keys and 'cnn1d_prediction' in leg.columns:
            delta = np.abs(leg.cnn1d_prediction.to_numpy(float) - predictions)
            audit['legacy_max_abs_diff_vs_frozen_V1'] = float(delta.max())
            audit['legacy_reference_mismatch'] = bool(delta.max() >= 1e-3)
        else:
            audit['legacy_reference_mismatch'] = True
            audit['legacy_max_abs_diff_vs_frozen_V1'] = None
    return audit


def preflight(args):
    # CRITICAL: streams GT150 to hash, but NEVER parses test observations or outcomes.
    hashes = files_hashes()
    counts = validate_index_without_test_values(DEFAULT_INDEX)
    phase = phase1_no_test_proof()
    reports = check_reports()
    v1_replay = reproduce_v1_from_frozen_validation()
    env = environment()
    protocol = json.loads(PROTOCOL.read_text(encoding='utf-8'))
    require(protocol['test_expected_rows_by_horizon'] == {'1':1177,'3':963,'6':642},
            'Effectifs preenregistres changes')
    obj = {'status': 'PRETEST_AUDIT_OK_TEST23_UNOPENED', 'created_utc': now(),
           'test_opened': False, 'models_refit': False, 'hashed_sources_without_test_value_extraction': True,
           'partition_counts': counts, 'phase1_counts': phase, 'reports': reports,
           'v1_validation_replay': v1_replay,
           'files_sha256': hashes, 'environment': env,
           'warnings': protocol['limitations'],
           'next': 'Examiner le rapport; geler formellement avec nom approbateur et acceptation des limites'}
    new_dir(args.out)
    write_json(args.out / 'preflight.json', obj)
    print(json.dumps({'status': obj['status'], 'counts': counts, 'model_v3':hashes['v3_model'],
                      'test_opened':False,
                      'v1_original_reference_reproduced':True,
                      'legacy_reference_mismatch':v1_replay.get('legacy_reference_mismatch'),
                      'out':str(args.out)}, indent=2, ensure_ascii=False))


def freeze(args):
    require(args.approved_by.strip(), 'Nom de la personne qui approuve le gel requis')
    require(args.acknowledge_retrospective_normalization is True,
            'Accepter explicitement la limite de normalisation retrospective GT150')
    prep = args.preflight / 'preflight.json'
    require(prep.is_file(), f'Preflight manquant: {prep}')
    old = json.loads(prep.read_text(encoding='utf-8'))
    require(old['status'] == 'PRETEST_AUDIT_OK_TEST23_UNOPENED', 'Preflight incorrect')
    require(old['files_sha256'] == files_hashes(), 'Fichier change depuis preflight: STOP')
    require(old['environment'] == environment(), 'Environnement change depuis preflight')
    frozen = {'status': 'M3_MODELS_AND_TEST_PROTOCOL_FROZEN', 'created_utc': now(),
              'approved_by': args.approved_by.strip(),
              'approval_type': 'technical_test_authorization_NOT_business_certification',
              'acknowledged_retrospective_normalization': True,
              'test_opened': False, 'models_refit': False,
              'preflight_sha256': sha256(prep),
              'files_sha256': old['files_sha256'],
              'environment': old['environment'],
              'v3_thresholds_locked': old['reports']['v3_thresholds_train_oof'],
              'protocol_sha256': old['files_sha256']['protocol'],
              'accepted_limitations': old['warnings']}
    new_dir(args.out)
    write_json(args.out / 'freeze.json', frozen)
    print(json.dumps({'status': frozen['status'], 'approved_by': frozen['approved_by'],
                      'freeze_sha256': sha256(args.out / 'freeze.json'),
                      'test_opened': False, 'next': 'predict puis score, une seule fois'},
                     indent=2, ensure_ascii=False))


def verify_freeze(freeze_dir: Path):
    file = freeze_dir / 'freeze.json'
    require(file.is_file(), f'Freeze manquant: {file}')
    fr = json.loads(file.read_text(encoding='utf-8'))
    require(fr['status'] == 'M3_MODELS_AND_TEST_PROTOCOL_FROZEN' and
            fr['acknowledged_retrospective_normalization'] is True, 'Gel incomplet')
    require(fr['files_sha256'] == files_hashes(), 'Un fichier/model/code a change depuis gel')
    require(fr['environment'] == environment(), 'Environnement change depuis gel')
    require('selected_model_weights_sha256' not in fr, 'Format gel inattendu')
    return fr, sha256(file)


def import_models():
    import torch
    import joblib
    sys.path.insert(0, str(M3))
    from entrainer_cnn1d import CNN1DMultiHorizon, predict as predict_v1
    sys.path.insert(0, str(M3 / 'persistance_v2' / 'src'))
    import persistence_v2 as v2
    sys.path.insert(0, str(M3 / 'optimisation_v3' / 'src'))
    import optimiser_v3 as v3

    m1 = CNN1DMultiHorizon()
    m1.load_state_dict(torch.load(MODEL_V1, map_location='cpu', weights_only=True))
    m1.eval()
    c = json.loads(V2_REPORT.read_text(encoding='utf-8'))['chosen_hyperparams']
    m2 = v2.PersistenceCNN(c['width'], c['dropout'])
    m2.load_state_dict(torch.load(MODEL_V2, map_location='cpu', weights_only=True))
    m2.eval()
    logistic = json.loads(LOGISTIC_V2.read_text(encoding='utf-8'))
    artifact = joblib.load(MODEL_V3)  # Trusted + sha256-pinned local file ONLY
    require(artifact.get('schema') == 'sillage_m3_v3_real_persistence_groupcv_v1', 'V3 schema incorrect')
    require(artifact['gt_sha256'] == EXPECTED_HASHES['gt150'], 'V3 source wrong')
    require(artifact['sklearn_version'] == '1.8.0', 'V3 sklearn incompatible')
    report = json.loads(V3_REPORT.read_text(encoding='utf-8'))
    require(artifact['threshold'] == report['gate_thresholds_train_only'],
            'Seuil V3 modifie vs rapport de developpement')
    return torch, m1, predict_v1, m2, v2, logistic, artifact, v3


def test_source(input_only: bool = False):
    """Only called after frozen authorization. Prediction trims all October 2026 targets."""
    idx = pd.read_csv(DEFAULT_INDEX, encoding='utf-8-sig', low_memory=False)
    require(idx.split.value_counts().to_dict() ==
            {'TRAIN_UNLABELED':94,'VALIDATION_HISTORICAL_LABELS':30,'TEST_UNLABELED':23},
            'Split unexpected')
    selected = set(idx.loc[idx.split.eq('TEST_UNLABELED'), 'topic_id'].astype(str))
    # All observations are loaded for data provenance; prediction logic reads only as-of histories.
    raw = pd.read_csv(DEFAULT_GT, encoding='utf-8-sig', low_memory=False)
    required = {'topic_id', 'country_iso2', 'period_start', 'value', 'is_synthetic',
                'data_status', 'normalization_scope_id'}
    require(required <= set(raw.columns), f'Colonnes GT150 absentes: {required-set(raw.columns)}')
    require(raw.is_synthetic.astype(str).str.lower().isin(['false','0']).all(),
            'Donnees synthetiques detectees')
    require(raw.data_status.eq('TECHNICAL_PASS_NOT_BUSINESS_VALIDATED').all(),
            'GT150 qualite inattendue')
    raw = raw.loc[raw.topic_id.astype(str).isin(selected)].copy()
    require(raw.topic_id.nunique() == 23, 'Nombre concepts TEST incorrect')
    raw['month'] = pd.to_datetime(raw.period_start, errors='raise').dt.strftime('%Y-%m')
    raw['value'] = pd.to_numeric(raw.value, errors='raise')
    require(raw.value.between(0, 100).all() and np.isfinite(raw.value.to_numpy(float)).all(),
            'Index GT invalide')
    require(not raw.duplicated(['topic_id', 'country_iso2', 'month']).any(), 'Doublons GT')
    if input_only:
        # In prediction mode, explicitly remove the final unseen target month.
        # As-of-specific features below always slice <= current month.
        raw = raw.loc[raw.month.le('2026-09')].copy()
    n_series = raw.groupby(['topic_id', 'country_iso2']).ngroups
    require(n_series == 107, f'Nombre series TEST inattendu: {n_series}')
    return raw, selected


def base_windows_without_labels(raw: pd.DataFrame, torch, v1, predict_v1, v2cnn, v2, logistic, v3_art, v3):
    """Only observe X[t-23:t] at each as_of; no Y future values are materialized here."""
    items = []
    asof_starts = '2025-11'
    cutoff = '2026-10'
    for (topic, country), g in raw.groupby(['topic_id', 'country_iso2'], sort=True):
        g = g.sort_values('month').reset_index(drop=True)
        require(g.normalization_scope_id.nunique() == 1, 'Normalization scope multiple')
        require(len(g) == 93 and g.month.iloc[0] == '2019-01' and g.month.iloc[-1] == '2026-09',
                f'Incomplete historical input source {topic}/{country}')
        expected = pd.period_range('2019-01', '2026-09', freq='M').astype(str)
        require(list(g.month) == list(expected), f'Non continuous months {topic}/{country}')
        observed_months = g.month.tolist()
        for i, current in enumerate(observed_months):
            if not (asof_starts <= current < cutoff):
                continue
            Xseq = g.iloc[i-23:i+1] if i >= 23 else None
            require(Xseq is not None and len(Xseq) == 24, 'Missing history')
            x = (Xseq.value.to_numpy(np.float32)[None, None, :]/100.)
            horizons = [h for h in (1,3,6) if str(pd.Period(current,freq='M')+h) <= cutoff]
            # target eligibility depends only on the calendar, never the numerical future value.
            mh = np.asarray(horizons, dtype=np.int64)
            XX = np.repeat(x, len(horizons), axis=0)
            v1_preds = predict_v1(v1, torch.from_numpy(XX).float(), torch.from_numpy(mh).long())*100
            qa = bool(v2.quality_gate(x)[0])
            v2_forecast = None
            score_v2_cnn = None
            score_v2_logistic = None
            p3 = None
            gate3 = None
            gate2 = None
            if 6 in horizons:
                v2_futures, probs_cnn = v2.infer(v2cnn, x)
                v2_forecast = v2_futures[0].tolist()
                score_v2_cnn = float(probs_cnn[0])
                score_v2_logistic = float(v2.infer_linear_json(x, logistic)[0])
                gate2 = str(v2.consensus_gate(np.array([score_v2_cnn]),
                                              np.array([score_v2_logistic]), np.array([qa]))[0])
                feat = v3.asof_features(x, pd.DataFrame({'topic_id':[topic],
                        'country_iso2':[country], 'as_of_month':[current]}))
                p3 = float(v3_art['model'].predict_proba(feat[v3_art['features']])[:, 1][0])
                gate3 = str(v3.gate(np.array([p3]), np.array([qa]),v3_art['threshold'])[0])
            for k, h in enumerate(horizons):
                # Baselines are strictly drawn from the 24-month historical input.
                vals = x[0,0,:]*100.
                baseline = {1: float(vals[-1]), 3: float(vals[-3:].mean()),
                            6: float(vals[len(vals)-12+(6-1)])}[h]
                items.append({
                    'topic_id': str(topic), 'country_iso2': str(country), 'as_of_month': current,
                    'horizon_months': h, 'target_month': str(pd.Period(current,freq='M')+h),
                    'pred_v1_index': float(v1_preds[k]), 'baseline_index':baseline,
                    'quality_eligible': qa if h==6 else '',
                    'v3_score_uncalibrated': p3 if h==6 else '',
                    'v3_gate_raw': gate3 if h==6 else '',
                    'v2_cnn_score_uncalibrated': score_v2_cnn if h==6 else '',
                    'v2_logistic_score_uncalibrated': score_v2_logistic if h==6 else '',
                    'v2_consensus_gate_raw': gate2 if h==6 else '',
                    'v2_future_6m_index_json': json.dumps(v2_forecast) if h==6 else '',
                    'normalization_scope_id': str(g.normalization_scope_id.iloc[-1]),
                })
    df = pd.DataFrame(items)
    require(len(df) == 2782, f'Incorrect blind TEST number of rows {len(df)}')
    require(df.groupby('horizon_months').size().to_dict() == {1:1177,3:963,6:642},
            'TEST row counts by horizon mismatch')
    require(df.topic_id.nunique() == 23 and
            df.groupby(['topic_id','country_iso2']).ngroups == 107, 'TEST concept/series mismatch')
    require(not df.duplicated(['topic_id','country_iso2','as_of_month','horizon_months']).any(),
            'Duplicate test prediction')
    require(all(df['target_month'] > df['as_of_month']), 'Target not later than asof')
    return df


def predict(args):
    require(args.authorize_test23, 'TEST23 refuse: passer --authorize-test23 explicitement')
    require(not (args.freeze / 'TEST23_CONSUMED.json').exists(), 'TEST deja consomme')
    frozen, frozen_sha = verify_freeze(args.freeze)
    torch, v1, predict_v1, v2cnn, v2, logistic, v3_art, v3 = import_models()
    raw, selected = test_source(input_only=True)
    predictions = base_windows_without_labels(raw, torch, v1, predict_v1, v2cnn, v2,
                                               logistic, v3_art, v3)
    new_dir(args.out)
    pth = args.out / 'predictions_blind.csv'
    predictions.to_csv(pth, index=False, encoding='utf-8-sig', float_format='%.10g')
    manifest = {
        'status': 'TEST23_PREDICTIONS_SEALED_WITHOUT_LABELS', 'created_utc': now(),
        'frozen_manifest_sha256': frozen_sha, 'source_gt_sha256': EXPECTED_HASHES['gt150'],
        'split_index_sha256':EXPECTED_HASHES['split_index'],
        'predictions_blind_sha256':sha256(pth),
        'n_rows':len(predictions),'by_horizon':predictions.horizon_months.value_counts().sort_index().to_dict(),
        'n_topics':23,'n_series':107,'test_labels_extracted':False, 'test_score_calculated':False,
        'models_refit':False, 'v3_thresholds_locked':frozen['v3_thresholds_locked'],
        'warning':'Do not open/edit the sealed predictions CSV before score. No refit or parameter changes.'}
    write_json(args.out / 'prediction_manifest.json', manifest)
    print(json.dumps({'status':manifest['status'], 'n_rows':len(predictions),
                      'n_topics':23, 'horizons':manifest['by_horizon'],
                      'predictions_sha256':manifest['predictions_blind_sha256'],
                      'test_labels_extracted':False,'out':str(args.out)},indent=2))


def load_observed_test_truth(pred, raw):
    # Only called in score stage AFTER blind predictions CSV is sealed and SHA verified.
    lookup = raw.set_index(['topic_id','country_iso2','month'])['value']
    key = pd.MultiIndex.from_frame(pred[['topic_id','country_iso2','target_month']].rename(
        columns={'target_month':'month'}))
    yy = lookup.reindex(key).to_numpy(float)
    require(np.isfinite(yy).all(), 'Missing observed real test targets')
    return yy


def metric_number(x, y):
    from sklearn.metrics import mean_absolute_error, mean_squared_error
    return {'MAE':float(mean_absolute_error(x,y)),
            'RMSE':float(np.sqrt(mean_squared_error(x,y))),
            'BIAS':float(np.mean(np.asarray(y)-np.asarray(x)))}


def metrics_safe(y, score, gate, qa):
    from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix, roc_auc_score, brier_score_loss
    y = np.asarray(y).astype(int); score=np.asarray(score,float);gate=np.asarray(gate,str);qa=np.asarray(qa,bool)
    accepted=np.isin(gate,['PERSISTANCE_PROBABLE','ESSOUFFLEMENT_PROBABLE']) & qa
    yes=gate[accepted]=='PERSISTANCE_PROBABLE'
    yy=y[accepted];nkeep=int(yes.sum());nfade=int((~yes).sum())
    pos = (gate=='PERSISTANCE_PROBABLE') & qa
    neg = (gate=='ESSOUFFLEMENT_PROBABLE') & qa
    confirmed_neg = neg & (y==0)
    eligible=qa
    if eligible.sum():
        abbr = score[eligible]>=.5
        auc = float(roc_auc_score(y[eligible],score[eligible])) if np.unique(y[eligible]).size==2 else None
        balanced05 = float(balanced_accuracy_score(y[eligible],abbr)) if np.unique(y[eligible]).size==2 else None
        brier = float(brier_score_loss(y[eligible],score[eligible]))
    else: auc=balanced05=brier=None
    return {
        'n_all':int(len(y)), 'n_quality_eligible':int(qa.sum()),
        'positive_prevalence_quality_eligible':float(y[qa].mean()) if qa.any() else None,
        'n_abstention_quality':int((~qa).sum()),
        'n_review_uncertainty':int((gate=='REVUE_INCERTITUDE').sum()),
        'n_accepted':int(accepted.sum()),
        'n_pred_persistence':nkeep, 'n_pred_essoufflement':nfade,
        'coverage_quality_eligible':float(accepted.sum()/qa.sum()) if qa.sum() else None,
        'auc_quality_eligible':auc, 'brier_uncalibrated_diagnostic':brier,
        'balanced_accuracy_quality_eligible_at_05_diagnostic':balanced05,
        'accuracy_accepted':float(accuracy_score(yy,yes)) if yy.size else None,
        'balanced_accuracy_accepted':float(balanced_accuracy_score(yy,yes)) if np.unique(yy).size==2 else None,
        'precision_persistence_accepted':float((y[pos]==1).mean()) if pos.any() else None,
        'precision_essoufflement_accepted':float((y[neg]==0).mean()) if neg.any() else None,
        'recall_fade_among_eligible':float(confirmed_neg.sum()/((y==0)&qa).sum()) if ((y==0)&qa).any() else None,
        'confusion_matrix_truth_rows_fade_0_keep_1': confusion_matrix(yy,yes,labels=[0,1]).tolist() if yy.size else None,
    }


def boot_cluster(pred_h6, reps=1500):
    """Concept-cluster bootstrap; descriptive uncertainty, not prospective proof."""
    topics = sorted(pred_h6.topic_id.unique())
    rng=np.random.default_rng(42)
    table={t:pred_h6.loc[pred_h6.topic_id==t] for t in topics}
    fields=['coverage_quality_eligible','accuracy_accepted','precision_persistence_accepted',
            'precision_essoufflement_accepted','balanced_accuracy_accepted']
    rows={key:[] for key in fields}
    for _ in range(reps):
        draw=rng.choice(topics,size=len(topics),replace=True)
        sample=pd.concat([table[t] for t in draw],ignore_index=True)
        m=metrics_safe(sample.true_persistence.to_numpy(), sample.v3_score_uncalibrated.to_numpy(),
                       sample.v3_gate_raw.to_numpy(), sample.quality_eligible.to_numpy(bool))
        for key in fields:
            if m[key] is not None:
                rows[key].append(m[key])
    return {key: {'CI95_low': float(np.percentile(vals,2.5)) if vals else None,
                  'CI95_high': float(np.percentile(vals,97.5)) if vals else None,
                  'bootstrap_replicates_defined':len(vals)} for key, vals in rows.items()}


def score(args):
    require(args.authorize_reveal_labels, 'TEST23 refuse: passer --authorize-reveal-labels')
    require(not (args.freeze / 'TEST23_CONSUMED.json').exists(),
            'TEST23 deja evalue; aucun deuxieme essai autorise')
    frozen, freeze_sha=verify_freeze(args.freeze)
    pred_path=args.predictions/'predictions_blind.csv'
    mf_path=args.predictions/'prediction_manifest.json'
    require(pred_path.is_file() and mf_path.is_file(), 'Predictions scellees absentes')
    pm=json.loads(mf_path.read_text(encoding='utf-8'))
    require(pm['status']=='TEST23_PREDICTIONS_SEALED_WITHOUT_LABELS', 'Prediction manifest statut incorrect')
    require(pm['test_labels_extracted'] is False and pm['frozen_manifest_sha256']==freeze_sha,
            'Predictions non aveugles ou gel different')
    require(sha256(pred_path)==pm['predictions_blind_sha256'], 'Predictions modifiees: STOP')
    require(pm['v3_thresholds_locked']==frozen['v3_thresholds_locked'],'Seuils modifies')
    require(not args.out.exists(), f'Dossier deja existant : {args.out}')
    df=pd.read_csv(pred_path,encoding='utf-8-sig',low_memory=False)
    require(len(df)==2782 and df.topic_id.nunique()==23, 'Nombre predictions incorrect')
    require(df.horizon_months.value_counts().to_dict()=={1:1177,3:963,6:642},
            'Fenetres TEST hors protocole')
    require(not df.duplicated(['topic_id','country_iso2','as_of_month','horizon_months']).any(),
            'Doublon prediction')
    raw,selected=test_source()
    df['target_real_index']=load_observed_test_truth(df,raw)
    for h in (1,3,6):
        part=df.loc[df.horizon_months.eq(h)]
        expected_asof=pd.PeriodIndex(part.as_of_month,freq='M')+h
        require((expected_asof.astype(str)==part.target_month.to_numpy()).all(),
                f'Mois cible mal aligne a horizon {h}')
    numeric=[];countries=[];bytopic=[]
    for h in (1,3,6):
        s=df.loc[df.horizon_months.eq(h)]
        for name,col in [('CNN1D_V1','pred_v1_index'),('BASELINE_PRE_SPECIFIED','baseline_index')]:
            r=metric_number(s.target_real_index,s[col]); numeric.append({'horizon_months':h,'method':name,
                'n':len(s),**r})
        for country,g in s.groupby('country_iso2'):
            b=metric_number(g.target_real_index,g['baseline_index'])
            m=metric_number(g.target_real_index,g.pred_v1_index)
            countries.append({'country_iso2':country,'horizon_months':h,'n':len(g),
                              'mae_cnn_v1':m['MAE'],'mae_baseline':b['MAE'],
                              'delta_mae_baseline_minus_v1':b['MAE']-m['MAE']})
        for topic,g in s.groupby('topic_id'):
            b=metric_number(g.target_real_index,g['baseline_index']);m=metric_number(g.target_real_index,g.pred_v1_index)
            bytopic.append({'topic_id':topic,'horizon_months':h,'n':len(g),
                            'mae_cnn_v1':m['MAE'],'mae_baseline':b['MAE']})
    h6=df.loc[df.horizon_months.eq(6)].copy().reset_index(drop=True)
    # CSVs containing blank QA values at M+1/M+3 may be parsed as object.
    # Explicit parsing avoids treating the nonempty string 'False' as True.
    qvalues=h6['quality_eligible'].astype(str).str.strip().str.lower().map({'true':True,'false':False})
    require(qvalues.notna().all(), 'Bad quality boolean in blind predictions')
    h6['quality_eligible']=qvalues.astype(bool)
    lookup=raw.set_index(['topic_id','country_iso2','month']).value
    months=pd.PeriodIndex(h6.as_of_month,freq='M')
    future=[]
    for j in range(1,7):
        indices=pd.MultiIndex.from_arrays([h6.topic_id,h6.country_iso2,(months+j).astype(str)])
        y=lookup.reindex(indices).to_numpy(float)
        require(np.isfinite(y).all(),f'M+{j} manquant pour le proxy')
        future.append(y)
    Y=np.stack(future,axis=1)
    # Rebuild history ONLY to compute the *pre-registered* proxy threshold. No new predictors.
    x_list=[]
    series_cache={(t,c):g.set_index('month').sort_index().value for (t,c),g in raw.groupby(['topic_id','country_iso2'])}
    for r in h6.itertuples():
        keys=pd.period_range(end=r.as_of_month,periods=24,freq='M').astype(str)
        obs=series_cache[(r.topic_id,r.country_iso2)].reindex(keys).to_numpy(float)
        require(np.isfinite(obs).all(), 'Missing historical X at test scoring')
        x_list.append(obs)
    XX=np.asarray(x_list,dtype=np.float32)[:,None,:]/100.
    sys.path.insert(0,str(M3/'persistance_v2'/'src'))
    import persistence_v2 as v2
    truth,support,ref=v2.true_persistence(Y,XX)
    require(np.array_equal(v2.quality_gate(XX),h6.quality_eligible.to_numpy(bool)),
            'QA changee entre predict et score')
    h6['true_persistence']=truth
    h6['threshold_reference_index']=ref
    h6['months_above_reference_actual']=support
    h6['true_six_months_index_json']=[json.dumps(list(a)) for a in Y]
    m_v3=metrics_safe(truth,h6.v3_score_uncalibrated,h6.v3_gate_raw,
                      h6.quality_eligible.to_numpy(bool))
    # Secondary V2 consensus (not a new model and no retuning).
    v2_score=(h6.v2_cnn_score_uncalibrated.to_numpy(float)+h6.v2_logistic_score_uncalibrated.to_numpy(float))/2.
    m_v2=metrics_safe(truth,v2_score,h6.v2_consensus_gate_raw,h6.quality_eligible.to_numpy(bool))
    v2_numeric=np.stack([json.loads(r) for r in h6.v2_future_6m_index_json],axis=0)
    v2_mae=float(np.abs(v2_numeric-Y).mean())
    mean3=np.broadcast_to((XX[:,0,-3:].mean(axis=1)*100)[:,None],Y.shape)
    v2_baseline_mae=float(np.abs(mean3-Y).mean())
    for country,g in h6.groupby('country_iso2'):
        cm=metrics_safe(g.true_persistence,g.v3_score_uncalibrated,g.v3_gate_raw,
                        g.quality_eligible.to_numpy(bool))
        countries.append({'country_iso2':country,'horizon_months':'PERSISTENCE_6M',
                          'n':len(g),'quality_eligible':cm['n_quality_eligible'],
                          'coverage':cm['coverage_quality_eligible'],
                          'accuracy_accepted':cm['accuracy_accepted'],
                          'precision_fade_accepted':cm['precision_essoufflement_accepted'],
                          'precision_keep_accepted':cm['precision_persistence_accepted']})
    boot=boot_cluster(h6)
    pre= json.loads(PROTOCOL.read_text(encoding='utf-8'))['exploratory_criteria_NOT_business_certification']
    positive={h:next(x for x in numeric if x['horizon_months']==h and x['method']=='BASELINE_PRE_SPECIFIED')['MAE']-
              next(x for x in numeric if x['horizon_months']==h and x['method']=='CNN1D_V1')['MAE'] for h in (1,3,6)}
    gates={
      'numeric_horizons_improved_2_of_3':sum(delta>0 for delta in positive.values())>=pre['minimum_horizons_MAE_V1_better_than_baseline'],
      'coverage_min_0_40':m_v3['coverage_quality_eligible'] is not None and m_v3['coverage_quality_eligible']>=pre['minimum_coverage_quality_eligible'],
      'balanced_acc_accepted_min_0_80':m_v3['balanced_accuracy_accepted'] is not None and m_v3['balanced_accuracy_accepted']>=pre['minimum_accepted_balanced_accuracy_if_two_classes'],
      'precision_maintien_min_0_90':m_v3['precision_persistence_accepted'] is not None and m_v3['precision_persistence_accepted']>=pre['minimum_precision_persistence_when_issued'],
      'precision_essoufflement_min_0_80':m_v3['precision_essoufflement_accepted'] is not None and m_v3['precision_essoufflement_accepted']>=pre['minimum_precision_fade_when_issued'],
    }
    new_dir(args.out)
    df.to_csv(args.out/'predictions_scored.csv',index=False,encoding='utf-8-sig')
    h6.to_csv(args.out/'persistence_scored.csv',index=False,encoding='utf-8-sig')
    pd.DataFrame(numeric).to_csv(args.out/'test23_numeric.csv',index=False,encoding='utf-8-sig')
    pd.DataFrame(countries).to_csv(args.out/'test23_by_country.csv',index=False,encoding='utf-8-sig')
    pd.DataFrame(bytopic).to_csv(args.out/'test23_by_topic.csv',index=False,encoding='utf-8-sig')
    report={
      'status':'TEST23_FINAL_SCORED_ONCE_NO_REFIT', 'created_utc':now(), 'n_test_topics':23,
      'n_test_series':107, 'n_numeric_prediction_rows':len(df),
      'n_persistence_windows':len(h6),
      'freeze_sha256':freeze_sha,'blind_predictions_sha256':sha256(pred_path),
      'numeric':numeric,'numeric_delta_baseline_minus_v1':positive,
      'v3_primary':m_v3,'v2_secondary':m_v2,
      'v2_numerical_6m_mae':v2_mae,'v2_ma3_baseline_6m_mae':v2_baseline_mae,
      'concept_cluster_bootstrap':boot, 'preregistered_exploratory_criteria':gates,
      'exploratory_all_criteria_met':bool(all(gates.values())),
      'model_weights_unchanged':True,
      'comparison_caveats':pre,
      'scientific_limits':json.loads(PROTOCOL.read_text(encoding='utf-8'))['limitations'],
      'human_decision_required':True,
      'no_business_certification':True,
      'no_retest_or_threshold_reselection_on_TEST23':True,
    }
    write_json(args.out/'test23_metrics.json',report)
    marker={'status':'TEST23_CONSUMED','scored_utc':now(),
            'report_sha256':sha256(args.out/'test23_metrics.json'),
            'predictions_sha256':sha256(pred_path),
            'freeze_sha256':freeze_sha, 'single_use':True}
    write_json(args.freeze/'TEST23_CONSUMED.json',marker)
    print(json.dumps({'status':report['status'],'topics':23,'numeric_delta_MAE':positive,
                      'accepted_n':m_v3['n_accepted'],
                      'v3_coverage':m_v3['coverage_quality_eligible'],
                      'v3_precision_keep':m_v3['precision_persistence_accepted'],
                      'v3_precision_fade':m_v3['precision_essoufflement_accepted'],
                      'criteria':gates,'out':str(args.out)},indent=2,ensure_ascii=False))


def parser():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('preflight',help='Hash/models/partitions, TEST23 values are never parsed')
    a.add_argument('--out',type=Path,required=True)
    a=sub.add_parser('freeze',help='Formal locking by named approver (not business certification)')
    a.add_argument('--preflight',type=Path,required=True)
    a.add_argument('--approved-by',type=str,required=True)
    a.add_argument('--acknowledge-retrospective-normalization',action='store_true')
    a.add_argument('--out',type=Path,required=True)
    a=sub.add_parser('predict',help='First TEST access: blind prediction, no labels')
    a.add_argument('--freeze',type=Path,required=True)
    a.add_argument('--out',type=Path,required=True)
    a.add_argument('--authorize-test23',action='store_true')
    a=sub.add_parser('score',help='Reveal TEST outcomes only after sealed prediction')
    a.add_argument('--freeze',type=Path,required=True)
    a.add_argument('--predictions',type=Path,required=True)
    a.add_argument('--out',type=Path,required=True)
    a.add_argument('--authorize-reveal-labels',action='store_true')
    return p


if __name__=='__main__':
    args=parser().parse_args()
    {'preflight':preflight,'freeze':freeze,'predict':predict,'score':score}[args.command](args)
