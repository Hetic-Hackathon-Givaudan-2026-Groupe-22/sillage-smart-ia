#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M3: test de l'effet OPERATIONNEL de M1 -> M2 -> CNN fige, pas un backtest.

Usage a la racine du depot :
  py -3.12 M3/integration_m1_m2_eval/compare_pipeline.py --run-id integration_courante_001

IMPORTANT : les sorties M2 ne sont PAS une entree du CNN1D V1 : les PREVISIONS
NUMERIQUES SONT IDENTIQUES, seule la decision d'afficher/revoir change.
Aucun train/fit, aucun acces aux cibles TEST, aucune evaluation d'accuracy.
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
# Les dependances M2/M3 sont chargees uniquement lors de l'execution complete,
# ce qui permet de tester les fonctions d'integration sans le modele M2.
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
M3 = ROOT/'M3'
M2 = ROOT/'M2'
HORIZONS = (1, 3, 6)
DEFAULT_GT = M2/'data'/'collecte_gt150'/'GT150_TECH_20261201T115640Z'/'csv'/'02_M3_M4_SERIES_94MOIS_TECH_PASS.csv'
DEFAULT_INDEX = M2/'SILLAGE_M2_V4'/'data'/'GT150_V32_FIGE'/'01_BASE_MAITRE'/'INDEX_147_CONCEPTS_SPLITS_LABELS.csv'

EXPECTED_CNN_SHA = 'bd9a366d7c7d7019b5d0ee25ba5e7071c0cddb649badc20684b9efd03e4bcf62'
EXPECTED_M2_SHA = '5332338396a67789fabc31125d547060b19f403976eb40aae96f277f85653f04'
EXPECTED_M1_SHA = '93c4ede307eeb7496cfe0284be215e3379460c0bcac4800a8a705e7eb88cc425'
CLEAR = 'CLASSIFICATION_EXPLOITABLE_SOUS_RESERVE_VALIDATION_METIER'
DEFAULT_M1 = M2/'integration_m1'/'m1_p0_4_signaux_reels_extrait.csv'
DEFAULT_CNN = M3/'runs'/'cnn_w24_v1'/'cnn1d_multihorizon_w24_state_dict.pt'
DEFAULT_M2 = M2/'SILLAGE_M2_V4'/'v43'/'runs'/'v43_dev_001'/'01_models'/'modele_v43.joblib'


def sha256(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1<<20),b''):
            h.update(chunk)
    return h.hexdigest()


def exact_hash(path, expected, description):
    if not Path(path).is_file():
        raise FileNotFoundError(f'{description} non trouve: {path}')
    got=sha256(path)
    if got!=expected:
        raise ValueError(f'{description}: SHA-256 different, stop. attendu={expected}, recu={got}')
    return got


def month_series(gt, selected_topics, as_of):
    """Prend uniquement les valeurs deja observees; verifie 24 mois consecutifs."""
    sub=gt.loc[gt.topic_id.isin(selected_topics) & gt.date.le(as_of)].copy()
    expected=pd.date_range(as_of-pd.DateOffset(months=23),as_of,freq='MS')
    rows=[]; windows=[]; horizons=[]; excluded=[]
    for (topic,country),g in sub.groupby(['topic_id','country_iso2'],sort=True):
        hist=g.set_index('date').sort_index()
        if not set(expected).issubset(set(hist.index)):
            excluded.append({'topic_id':topic,'country_iso2':country,'reason':'HISTORIQUE_24M_INCOMPLET'})
            continue
        x=hist.loc[expected,'value'].to_numpy(dtype=np.float32)
        if not np.isfinite(x).all() or np.any((x<0)|(x>100)):
            excluded.append({'topic_id':topic,'country_iso2':country,'reason':'VALEUR_GT_INVALIDE'})
            continue
        for h in HORIZONS:
            windows.append(x[None,:]/100.0)
            horizons.append(h)
            rows.append({'topic_id':topic,'country_iso2':country,'as_of_month':as_of.strftime('%Y-%m'),
                         'horizon_months':h,'target_month':(as_of+pd.DateOffset(months=h)).strftime('%Y-%m')})
    if not rows: raise ValueError('Aucune fenetre 24 mois, verifier dates/GT')
    return pd.DataFrame(rows),np.stack(windows),np.array(horizons,dtype=np.int64),pd.DataFrame(excluded)


def apply_policy(forecasts, m2):
    """Enrichissement avec M2, aucune modification des chiffres du CNN."""
    needed={'topic_id','classification','operational_gate','qa_signal','as_of_month'}
    if not needed.issubset(m2.columns):raise ValueError(f'Champs M2 absents: {needed-set(m2.columns)}')
    if m2.topic_id.duplicated().any():raise ValueError('M2 retourne plusieurs statuts pour un topic')
    fields=['topic_id','classification','operational_gate','qa_signal','as_of_month']
    optional=['score_orientation_non_calibre','risque_ambiguite_synthetique_non_calibre','context_saisonnier','context_pays_divergents']
    fields+= [c for c in optional if c in m2]
    result=forecasts.merge(m2[fields].rename(columns={'as_of_month':'m2_as_of_month',
                        'classification':'m2_classification','operational_gate':'m2_operational_gate',
                        'qa_signal':'m2_qa_signal'}),on='topic_id',how='left',validate='many_to_one')
    if result.m2_operational_gate.isna().any():raise ValueError('Au moins un concept CNN sans statut M2')
    if not result.m2_as_of_month.eq(result.as_of_month).all():
        raise ValueError('M2 et CNN ne sont pas evalues a la meme date')
    result['publication_policy']=np.where(result.m2_operational_gate.eq(CLEAR),'AFFICHABLE_SOUS_RESERVE_METIER','REVUE_HUMAINE_AVANT_AFFICHAGE')
    result['prediction_apres_gate']=result.cnn_v1_prediction.where(result.m2_operational_gate.eq(CLEAR))
    # Jamais d'ajustement numerique: si une prediction est visible elle reste strictement celle du CNN.
    visible=result.prediction_apres_gate.notna()
    if not np.allclose(result.loc[visible,'prediction_apres_gate'],result.loc[visible,'cnn_v1_prediction'],rtol=0,atol=0):
        raise AssertionError('La politique ne doit pas changer les chiffres CNN')
    return result


def run(args):
    import torch
    import joblib
    sys.path.insert(0,str(M3))
    sys.path.insert(0,str(M2/'integration_m1'))
    sys.path.insert(0,str(M2/'SILLAGE_M2_V4'/'v43'))
    from entrainer_cnn1d import CNN1DMultiHorizon
    from prepare_m3 import read_validate
    from valider_m1_m2 import read_m1
    import run_v43 as v43

    if not args.run_id.replace('_','').replace('-','').isalnum():raise ValueError('run-id alphanumerique')
    out=HERE/'runs'/args.run_id
    if out.exists():raise FileExistsError(f'Run existe deja: {out}')
    as_of=pd.Timestamp(args.as_of+'-01')
    if as_of.strftime('%Y-%m') != args.as_of:
        raise ValueError('Date attendue YYYY-MM')
    if as_of > pd.Timestamp('2026-10-01') or as_of < pd.Timestamp('2020-12-01'):
        raise ValueError('Cette version utilise la collecte GT150 2019-01..2026-10 et fenetres 24m')

    hashes={'cnn': exact_hash(args.cnn, EXPECTED_CNN_SHA,'CNN V1 gele'),
            'm2': exact_hash(args.m2, EXPECTED_M2_SHA,'M2 V4.3 gele')}
    if Path(args.m1).resolve()==DEFAULT_M1.resolve():
        hashes['m1']=exact_hash(args.m1, EXPECTED_M1_SHA,'M1 P0 officiel du test')
    else:
        hashes['m1']=sha256(args.m1)
    gt, index, quality, gt_audit=read_validate(args.gt,args.index,expected_release=True)
    hashes['gt150']=gt_audit['source_gt_sha256']
    hashes['index']=gt_audit['source_index_sha256']
    events, m1meta=read_m1(Path(args.m1))
    eligible=events.loc[events.as_of.le(as_of)].copy()
    eligible=eligible.merge(index[['topic_id','split']],on='topic_id',how='left',validate='one_to_one')
    excluded_test=eligible.loc[eligible.split.eq('TEST_UNLABELED')].copy()
    eligible=eligible.loc[eligible.split.ne('TEST_UNLABELED')].copy()
    eligible=eligible.loc[eligible.topic_id.isin(gt.topic_id)].copy()
    if eligible.empty:raise ValueError('Aucun concept M1 autorise pour le test sans ouvrir le split TEST')

    raw, X, H, skipped=month_series(gt, set(eligible.topic_id),as_of)
    m2raw=gt.loc[gt.topic_id.isin(set(raw.topic_id))&gt.date.le(as_of)].copy()
    if m2raw.empty or m2raw.date.max()!=as_of:raise ValueError('Historique M2 absent a la date de decision')
    if (m2raw.date>as_of).any():raise AssertionError('Observation future dans M2')
    # Le modele M2 deja gele a ete entraine sur des donnees jusqu'en 2026-10.
    # Ce test est une inference a date d'octobre 2026, jamais un backtest M2.
    m2_artifact=joblib.load(args.m2)  # seulement modele du projet dont SHA a ete verifie
    if m2_artifact.get('model_version')!=v43.MODEL_VERSION:raise ValueError('Version M2 erronee')
    m2_out,_=v43.predict_topics(m2_artifact['classifier'],m2_artifact['ambiguity_detector'],m2_artifact['ambiguity_threshold'],m2raw)
    network=CNN1DMultiHorizon()
    state=torch.load(args.cnn,map_location='cpu',weights_only=True)
    network.load_state_dict(state)
    network.eval()
    with torch.inference_mode():
        pred=(network(torch.from_numpy(X).float(),torch.from_numpy(H).long()).clamp(0,1)*100).numpy()
    raw['cnn_v1_prediction']=pred
    results=apply_policy(raw,m2_out)
    results=results.merge(eligible[['topic_id','as_of','n_signals_m1','n_countries_alerted']],on='topic_id',how='left',validate='many_to_one')
    results['m1_derniere_alerte']=results['as_of'].dt.strftime('%Y-%m')
    results=results.drop(columns='as_of')

    n_topics=int(results.topic_id.nunique())
    allowed=results.m2_operational_gate.eq(CLEAR)
    report={'status':'DIAGNOSTIC_OPERATIONNEL_M1_M2_M3_SANS_ENTRAINEMENT',
            'as_of_month':args.as_of,
            'm1_lot':'P0 historique 4 concepts' if Path(args.m1).resolve()==DEFAULT_M1.resolve() else 'Fichier M1 externe fourni',
            'n_m1_topics_total':int(len(events)),
            'n_topics_m1_before_asof_not_test':int(len(eligible)),
            'n_test_topics_excluded':int(len(excluded_test)),
            'n_topics_m2_and_cnn':n_topics,
            'n_predictions_cnn_raw':int(len(results)),
            'n_predictions_affichables':int(allowed.sum()),
            'n_predictions_sous_revue':int((~allowed).sum()),
            'n_topics_affichables':int(results.loc[allowed,'topic_id'].nunique()),
            'n_topics_sous_revue':int(results.loc[~allowed,'topic_id'].nunique()),
            'm2_gates_by_topic':{str(k):int(v) for k,v in m2_out.operational_gate.value_counts().items()},
            'numeric_forecasts_changed_by_m1_m2':False,
            'numeric_forecast_accuracy_improvement':None,
            'training_performed':False,'m1_m2_are_cnn_v1_input_features':False,
            'test_targets_accessed':False,
            'sha256':hashes,
            'limitations':['Les decisions M2 servent seulement au filtre qualite, pas au calcul numerique CNN.',
                           'Le lot P0 M1 ne couvre que quatre concepts historiques : ce ne sont pas necessairement les nouvelles tendances octobre 2026.',
                           'Les predictions visent les mois post-octobre 2026, absents de GT150: aucune MAE de prevision possible.',
                           'Le CNN V1 a ete entraine SANS M1/M2: pour mesurer un gain de precision, un autre protocole est requis.',
                           'GT150 est normalise retrospectivement; la certitude prospective est limitee.',
                           'Les 23 concepts TEST du CNN n ont pas ete lus comme cibles.',
                           'Les labels historiques M2 ne prouvent pas la precision reelle.'],
            'created_utc':datetime.now(timezone.utc).isoformat()}
    out.mkdir(parents=True,exist_ok=False)
    results.to_csv(out/'comparaison_par_concept_pays_horizon.csv',index=False,encoding='utf-8-sig')
    m2_out.to_csv(out/'predictions_m2_courantes.csv',index=False,encoding='utf-8-sig')
    eligible.to_csv(out/'concepts_m1_selectionnes.csv',index=False,encoding='utf-8-sig')
    if not skipped.empty: skipped.to_csv(out/'series_exclues_historique_incomplet.csv',index=False)
    (out/'rapport_comparaison.json').write_text(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf-8')
    print(json.dumps({**report,'sortie':str(out)},ensure_ascii=False,indent=2))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--run-id',default='integration_courante_001')
    ap.add_argument('--as-of',default='2026-10')
    ap.add_argument('--cnn',type=Path,default=DEFAULT_CNN)
    ap.add_argument('--m2',type=Path,default=DEFAULT_M2)
    ap.add_argument('--m1',type=Path,default=DEFAULT_M1)
    ap.add_argument('--gt',type=Path,default=DEFAULT_GT)
    ap.add_argument('--index',type=Path,default=DEFAULT_INDEX)
    run(ap.parse_args())

if __name__=='__main__':main()
