#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SILLAGE M3 / Phase 1. Audit et fenetrage GT150 SANS utilisation du futur.

Commandes depuis sillage-ia :
  py -3.12 M3/prepare_m3.py audit
  py -3.12 M3/prepare_m3.py build --run-id phase1_gt150_w24_001

AUCUN fit. AUCUN acces a des predictions M2 historiques. Le TEST n'est pas exporte.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEFAULT_GT = ROOT / 'M2' / 'data' / 'collecte_gt150' / 'GT150_TECH_20261201T115640Z' / 'csv' / '02_M3_M4_SERIES_94MOIS_TECH_PASS.csv'
DEFAULT_INDEX = ROOT / 'M2' / 'SILLAGE_M2_V4' / 'data' / 'GT150_V32_FIGE' / '01_BASE_MAITRE' / 'INDEX_147_CONCEPTS_SPLITS_LABELS.csv'
EXPECTED_GT_SHA256 = 'c52ad6010a4854543a217005af00c1e66829b7e5e776245da76e1fa97d751c13'
EXPECTED_ROWS = 59784
EXPECTED_TOPICS = 147
EXPECTED_SERIES = 636
EXPECTED_COUNTS = {'TRAIN_UNLABELED': 94, 'VALIDATION_HISTORICAL_LABELS': 30, 'TEST_UNLABELED': 23}
EXPECTED_STATUS = 'TECHNICAL_PASS_NOT_BUSINESS_VALIDATED'
TRAIN_END = pd.Timestamp('2024-10-01')
VAL_START = pd.Timestamp('2024-11-01')
VAL_END = pd.Timestamp('2025-10-01')
TEST_START = pd.Timestamp('2025-11-01')
TEST_END = pd.Timestamp('2026-10-01')
DEFAULT_HORIZONS = [1, 3, 6]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def _must(condition: bool, message: str):
    if not condition:
        raise ValueError(message)


def read_validate(gt_path: Path, index_path: Path, *, expected_release: bool = True):
    _must(gt_path.is_file(), f'GT150 introuvable : {gt_path}')
    _must(index_path.is_file(), f'Index des splits introuvable : {index_path}')
    gt_sha = sha256(gt_path)
    if expected_release:
        _must(gt_sha == EXPECTED_GT_SHA256,
              f'Empreinte GT150 differente. STOP. Attendu={EXPECTED_GT_SHA256}; recu={gt_sha}. Auditer la version de la source.')
    gt = pd.read_csv(gt_path, encoding='utf-8-sig', low_memory=False)
    idx = pd.read_csv(index_path, encoding='utf-8-sig', low_memory=False)
    gt_required = {'topic_id', 'country_iso2', 'period_start', 'value', 'is_synthetic', 'data_status', 'normalization_scope_id', 'source'}
    idx_required = {'topic_id', 'split'}
    _must(gt_required <= set(gt.columns), f'Colonnes GT150 absentes : {sorted(gt_required-set(gt.columns))}')
    _must(idx_required <= set(idx.columns), f'Colonnes index absentes : {sorted(idx_required-set(idx.columns))}')
    gt['topic_id'] = gt.topic_id.astype(str).str.strip()
    gt['country_iso2'] = gt.country_iso2.astype(str).str.strip().str.upper()
    idx['topic_id'] = idx.topic_id.astype(str).str.strip()
    _must(not gt.topic_id.eq('').any(), 'Concept GT150 vide')
    _must(not idx.topic_id.duplicated().any(), 'Concept duplique dans index des splits')
    _must(not gt.country_iso2.eq('').any(), 'Pays vide dans GT150')
    _must(gt['is_synthetic'].astype(str).str.lower().isin(['false', '0']).all(), 'Refus : ligne synthetique ou is_synthetic incertain')
    _must(gt['data_status'].eq(EXPECTED_STATUS).all(), 'Dossier GT150 non TECH_PASS ou statut mixte')
    gt['date'] = pd.to_datetime(gt['period_start'], errors='raise')
    _must(gt.date.dt.day.eq(1).all(), 'Dates GT150 pas au 1er du mois')
    gt['value'] = pd.to_numeric(gt['value'], errors='raise')
    _must(bool(np.isfinite(gt.value.to_numpy(float)).all()) and gt.value.between(0,100).all(), 'Indice invalide (0..100 attendu)')
    _must(not gt.duplicated(['topic_id', 'country_iso2', 'date']).any(), 'Lignes GT150 en doublon')
    _must(gt.normalization_scope_id.notna().all(), 'Scope de normalisation manquant')
    _must(set(gt.topic_id) == set(idx.topic_id), 'GT150 et index des splits : concepts non identiques')
    counts = idx['split'].value_counts().to_dict()
    _must(set(counts) == set(EXPECTED_COUNTS), f'Noms des partitions inconnus : {counts}')
    if expected_release:
        _must(counts == EXPECTED_COUNTS, f'Effectifs splits inattendus : {counts}')
        _must(len(gt) == EXPECTED_ROWS, f'Observations inattendues : {len(gt)}')
        _must(gt.topic_id.nunique() == EXPECTED_TOPICS, 'Concepts GT150 inattendus')
        _must(gt.groupby(['topic_id','country_iso2']).ngroups == EXPECTED_SERIES, 'Nombre de series inattendu')
    groups = list(gt.groupby(['topic_id','country_iso2'], sort=True))
    stats = []
    for (topic,country), group in groups:
        g = group.sort_values('date')
        _must(g.normalization_scope_id.nunique() == 1, f'Scope multiple: {topic}/{country}')
        expected = pd.date_range(g.date.iloc[0], g.date.iloc[-1], freq='MS')
        _must(len(g) == len(expected) and np.array_equal(g.date.to_numpy(dtype='datetime64[ns]'), expected.to_numpy()),
              f'Serie mensuelle discontinue: {topic}/{country}')
        stats.append({'topic_id':topic, 'country_iso2':country, 'months':len(g),
                      'first_month':g.date.iloc[0].strftime('%Y-%m'),
                      'last_month':g.date.iloc[-1].strftime('%Y-%m'),
                      'zeros_fraction':round(float((g.value == 0).mean()),6),
                      'normalization_scope_id':str(g.normalization_scope_id.iloc[0])})
    gt['split'] = gt.topic_id.map(idx.set_index('topic_id')['split'])
    _must(gt.split.notna().all(), 'Lignes orphelines apres association des splits')
    audit = {'status':'M3_GT150_AUDIT_OK', 'source_gt_sha256':gt_sha,
             'source_index_sha256':sha256(index_path), 'n_observations':int(len(gt)),
             'n_topics':int(gt.topic_id.nunique()), 'n_series':len(groups),
             'topics_per_split':{str(k):int(v) for k,v in counts.items()},
             'min_months_per_series':min(x['months'] for x in stats),
             'max_months_per_series':max(x['months'] for x in stats),
             'first_month':min(x['first_month'] for x in stats),
             'last_month':max(x['last_month'] for x in stats),
             'source_status':EXPECTED_STATUS,
             'model_m2_used':False,
             'warning_normalization':'Google Trends retrospectif : export normalise sur fenetre incluant potentiellement le futur; ce backtest n est pas une validation prospective parfaite.',
             'warning_splits':'Les 30 topics de VALIDATION ont des labels historiques non independants de M2 ; M3 utilise uniquement les cibles quantitatives GT150, jamais ces labels.',
             'warning_data':'TECH_PASS n est pas une validation metier ni un volume de ventes.'}
    return gt,idx,pd.DataFrame(stats),audit


def make_windows(gt: pd.DataFrame, *, window: int, horizons: list[int]):
    if window < 12 or window > 72:
        raise ValueError('window doit etre entre 12 et 72 mois')
    if not horizons or any(h < 1 or h > 12 for h in horizons) or len(set(horizons)) != len(horizons):
        raise ValueError('horizons distincts entre 1 et 12 obligatoires')
    payload = {'train': {'X':[], 'y':[], 'rows':[]},'validation': {'X':[], 'y':[], 'rows':[]}}
    test_reserved_counts = {str(h):0 for h in horizons}
    drop_counts = {'missing_history':0,'outside_predefined_partitions':0}
    for (topic,country),g in gt.groupby(['topic_id','country_iso2'], sort=True):
        g = g.sort_values('date').reset_index(drop=True)
        values = g.value.to_numpy(float)
        dates = g.date.to_numpy(dtype='datetime64[ns]')
        split = str(g.split.iloc[0]); norm = str(g.normalization_scope_id.iloc[0])
        for pos in range(window-1,len(values)):
            as_of = pd.Timestamp(dates[pos])
            X = values[pos-window+1:pos+1].astype(np.float32)/100.0
            _must(len(X)==window, 'Fenetre de taille incorrecte')
            for h in horizons:
                j = pos+h
                if j>=len(values): continue
                target = pd.Timestamp(dates[j])
                group = None
                if split=='TRAIN_UNLABELED' and target <= TRAIN_END:
                    group='train'
                elif split=='VALIDATION_HISTORICAL_LABELS' and VAL_START <= as_of and target <= VAL_END:
                    group='validation'
                elif split=='TEST_UNLABELED' and TEST_START <= as_of and target <= TEST_END:
                    test_reserved_counts[str(h)] += 1
                    continue  # Important : aucun tenseur ni target TEST n'est sauvegarde.
                else:
                    drop_counts['outside_predefined_partitions'] += 1
                    continue
                month_prev_year = pos + h - 12
                _must(0 <= month_prev_year <= pos, f'Saisonniere indisponible: window={window}, h={h}')
                last_value = float(values[pos])
                payload[group]['X'].append(X.copy())
                payload[group]['y'].append(float(values[j])/100.0)
                payload[group]['rows'].append({
                    'topic_id':str(topic), 'country_iso2':str(country),
                    'as_of_month':as_of.strftime('%Y-%m'), 'target_month':target.strftime('%Y-%m'),
                    'horizon_months':int(h), 'target_value':float(values[j]),
                    'baseline_last_value':last_value,
                    'baseline_seasonal_12m':float(values[month_prev_year]),
                    'baseline_ma3':float(np.mean(values[max(0,pos-2):pos+1])),
                    'normalization_scope_id':norm,
                    'data_status':EXPECTED_STATUS,
                    'split':group,
                })
    result = {}
    for group,pack in payload.items():
        if not pack['X']:
            raise ValueError(f'Pas de fenetres dans {group}, verifier dates/config')
        X = np.stack(pack['X']).astype(np.float32)[:,None,:]
        y = np.array(pack['y'], dtype=np.float32)
        meta = pd.DataFrame(pack['rows'])
        _must(not meta.duplicated(['topic_id','country_iso2','as_of_month','horizon_months']).any(), f'Doublons fenetres {group}')
        _must(np.isfinite(X).all() and np.isfinite(y).all(), f'NaN/Inf {group}')
        result[group] = (X, y, meta)
    tr = set(result['train'][2].topic_id)
    va = set(result['validation'][2].topic_id)
    te = set(gt.loc[gt.split=='TEST_UNLABELED','topic_id'])
    _must(not (tr&va or tr&te or va&te), 'Fuite de topic entre partitions')
    _must(pd.to_datetime(result['train'][2].target_month).max() <= TRAIN_END, 'Target train dans futur')
    _must(pd.to_datetime(result['validation'][2].target_month).max() <= VAL_END, 'Target validation dans futur')
    _must(pd.to_datetime(result['validation'][2].as_of_month).min() >= VAL_START, 'As-of validation trop ancien')
    return result, test_reserved_counts, drop_counts


def serialize(run_dir: Path, results, stats, audit, window, horizons, test_reserved_counts, dropped):
    if run_dir.exists():
        raise FileExistsError(f'Run existant : {run_dir} (on necrase jamais un resultat)')
    run_dir.mkdir(parents=True, exist_ok=False)
    summary={}
    for split,(X,y,meta) in results.items():
        np.savez_compressed(run_dir/f'{split}_w{window}.npz', X=X, y=y,
                            horizons=meta.horizon_months.to_numpy(dtype=np.int16))
        meta.to_csv(run_dir/f'{split}_metadata.csv',index=False, encoding='utf-8-sig')
        summary[split]={'n_windows':int(len(meta)), 'n_topics':int(meta.topic_id.nunique()),
                        'n_series':int(meta.groupby(['topic_id','country_iso2']).ngroups),
                        'per_horizon':{str(k):int(v) for k,v in meta.horizon_months.value_counts().sort_index().items()},
                        'first_asof':str(meta.as_of_month.min()), 'last_asof':str(meta.as_of_month.max()),
                        'first_target':str(meta.target_month.min()), 'last_target':str(meta.target_month.max())}
    stats.to_csv(run_dir/'quality_series_audit.csv',index=False, encoding='utf-8-sig')
    manifest={**audit, 'status':'M3_PHASE1_BUILD_COMPLETE_TEST_UNOPENED',
              'created_utc':datetime.now(timezone.utc).isoformat(),
              'window_months':window,'horizons_months':horizons,
              'period_bounds':{'train_targets_end':'2024-10','validation_asof_start':'2024-11',
                               'validation_targets_end':'2025-10','test_asof_start':'2025-11',
                               'test_targets_end':'2026-10'},
              'datasets':summary,'test_reserved_only_counts_by_horizon':test_reserved_counts,
              'excluded_window_counts':dropped,
              'test_labels_exported':False,'test_predictions_computed':False,
              'm2_v43_used_as_historical_feature':False,'m1_event_features_used_in_training':False,
              'no_model_trained':True,
              'next_step':'Evaluer les baselines sur validation avant CNN; ne pas ouvrir TEST avant gel de modele.'}
    (run_dir/'manifest_phase1.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    return manifest


def build_parser():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    for name in ('audit','build'):
        c=sub.add_parser(name)
        c.add_argument('--gt',type=Path,default=DEFAULT_GT)
        c.add_argument('--index',type=Path,default=DEFAULT_INDEX)
        if name=='build':
            c.add_argument('--window',type=int,default=24)
            c.add_argument('--horizons',type=int,nargs='+',default=DEFAULT_HORIZONS)
            c.add_argument('--run-id',default='phase1_gt150_w24_001')
    return p


def main():
    args=build_parser().parse_args()
    gt,idx,stats,audit=read_validate(args.gt,args.index)
    if args.command=='audit':
        print(json.dumps(audit,ensure_ascii=False,indent=2)); return
    if not args.run_id.replace('_','').replace('-','').isalnum():
        raise ValueError('--run-id doit etre un nom simple sans chemin')
    result,test_counts,dropped=make_windows(gt,window=args.window,horizons=args.horizons)
    summary=serialize(HERE/'runs'/args.run_id,result,stats,audit,args.window,args.horizons,test_counts,dropped)
    print(json.dumps({k:summary[k] for k in ('status','source_gt_sha256','window_months','horizons_months','datasets','test_reserved_only_counts_by_horizon','test_labels_exported','m2_v43_used_as_historical_feature','no_model_trained')},ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
