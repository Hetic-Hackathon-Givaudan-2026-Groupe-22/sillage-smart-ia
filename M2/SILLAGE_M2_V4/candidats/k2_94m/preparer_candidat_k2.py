#!/usr/bin/env python3
"""Crée un NOUVEAU artefact M2 K=2/94m et audite TRAIN/TEST/VALIDATION.

Ne touche pas au modèle essai_001 ; n'ouvre JAMAIS la réserve synthétique 200.
La validation sur 30 labels mesure un accord HISTORIQUE, non une performance commerciale.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import silhouette_score

V4 = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(V4))
import run_m2_v4 as base
from src.m2_model import M2V4, FEATURE_COLUMNS, individual_score


def write_json(path, data):
    with path.open('x',encoding='utf-8') as f:
        json.dump(data,f,indent=2,ensure_ascii=False,allow_nan=False)


def write_csv(path, data):
    with path.open('x',encoding='utf-8-sig',newline='') as f:
        data.to_csv(f,index=False)


def quality_gate(raw):
    """Reprend les seuils exploratoires du QA réel 23, sans les optimiser ici.
    Les résultats sont INDICATIFS et non un indicateur commercial calibré.
    """
    groups=[]
    for topic,d in raw.groupby('topic_id',sort=True):
        by_country=[]
        for country,g in d.groupby('country_iso2',sort=True):
            x=g.sort_values('date').value.to_numpy(float)
            if not len(x):continue
            now=float(x[-12:].mean())
            old=float(x[-24:-12].mean()) if len(x)>=24 else now
            by_country.append({
                'recent':now, 'weak':bool(now<5 or np.mean(x[-12:]==0)>=0.75),
                'slope':now-old
            })
        frac=float((d.value.to_numpy(float)==0).mean())
        n=len(by_country)
        weak=sum(g['weak'] for g in by_country)
        rising=any(g['slope']>3 for g in by_country)
        falling=any(g['slope']<-3 for g in by_country)
        median_recent=float(np.median([g['recent'] for g in by_country])) if n else 0
        blocked=frac>=.65 or n<3 or median_recent<5
        warning=frac>=.35 or weak>0 or (rising and falling)
        qa='BLOQUE_SIGNAL' if blocked else ('REVUE_QUALITE' if warning else 'SIGNAL_ANALYSABLE')
        groups.append({'topic_id':topic,'qa_signal':qa,'n_countries_qa':n,
                       'zeros_pct':round(100*frac,2),'median_last12':round(median_recent,3),
                       'weak_countries':weak,'markets_mixed_direction':bool(rising and falling)})
    return pd.DataFrame(groups)


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--run-id',default='candidat_k2_94m_001')
    args=cli.parse_args()
    runid=base.valid_run_id(args.run_id)
    if runid=='essai_001': raise ValueError('Refus de remplacer essai_001')
    run=V4/'runs'/runid
    if run.exists():raise FileExistsError(f'Run déjà existant, aucun écrasement: {run}')
    base.manifest_hashes(base.COPIED_ARCHIVE)
    base.verify_topic_disjoint()
    frames={}
    for kind in ('train','test','validation'):
        frames[kind],_=base.read_split(kind,with_labels=False)
    train_ids=set(frames['train'].topic_id)
    test_ids=set(frames['test'].topic_id)
    val_ids=set(frames['validation'].topic_id)
    assert (len(train_ids),len(test_ids),len(val_ids))==(94,23,30)
    assert not train_ids&test_ids and not train_ids&val_ids and not test_ids&val_ids
    assert len(train_ids|test_ids|val_ids)==147
    assert not any('label' in f.columns or 'reference_label' in f.columns for f in frames.values())

    cutoff=pd.to_datetime(frames['train'].period_start).max()
    datasets={}
    for key,frame in frames.items():
        features,audit=base.features_from_frame(frame,cutoff,expected=base.EXPECTED[key][0])
        datasets[key]=(features,audit)

    tr=datasets['train'][0]
    scaler=StandardScaler().fit(tr[FEATURE_COLUMNS].to_numpy(float))
    scaled=scaler.transform(tr[FEATURE_COLUMNS].to_numpy(float))
    km=KMeans(n_clusters=2,n_init=20,random_state=42).fit(scaled)
    counts=np.bincount(km.labels_,minlength=2)
    if counts.min()<2:raise ValueError('Cluster trop petit')
    per=individual_score(tr)
    means={int(c):float(per[km.labels_==c].mean()) for c in range(2)}
    model=M2V4(scaler=scaler,kmeans=km,cluster_means=means,
               k_diagnostic={'chosen_k':2,'experimental_fixed_k':True,
                             'silhouette':float(silhouette_score(scaled,km.labels_)),
                             'cluster_counts':counts.tolist()})
    pred={k:model.predict(v[0]) for k,v in datasets.items()}

    # QA disponible uniquement pour l'aide à la décision; PAS utilisé par KMeans.
    qa={}
    for kind in ('test','validation'):
        normal=base.normalize_input(frames[kind])
        qa[kind]=quality_gate(normal)
        pred[kind]=pred[kind].merge(qa[kind],on='topic_id',validate='one_to_one')
        pred[kind]['operational_gate'] = np.select([
            pred[kind].qa_signal.eq('BLOQUE_SIGNAL'),
            pred[kind].qa_signal.eq('REVUE_QUALITE')|pred[kind].decision_status.eq('A_REVOIR')
        ],['ABSTENTION_QUALITE','REVUE_REQUISE'],default='HYPOTHESE_NON_VALIDEE_METIER')

    # Les 30 références ne sont lues qu'APRÈS l'entraînement et toutes les prédictions.
    labelframe,_=base.read_split('validation',with_labels=True)
    labels=labelframe[['topic_id','reference_label']].drop_duplicates()
    compared=pred['validation'].merge(labels,on='topic_id',validate='one_to_one')
    met,cm,per_class=base.metrics_of_labeled(compared)
    errs=compared[compared.classification!=compared.reference_label]

    old=V4/'runs'/'essai_001'/'03_validation'/'metriques_validation_30.json'
    old_metric=json.loads(old.read_text(encoding='utf-8')) if old.exists() else None
    summary={
        'run_id':runid,'model_kind':'M2_V4_CANDIDAT_K2_94M','fit_topics':len(train_ids),
        'test_topics':len(test_ids),'historical_validation_topics':len(val_ids),
        'no_topics_overlap':True,'labels_used_in_fit':False,
        'model_used_for_30_predictions_without_fit':True,
        'k':2,'window_months':94,'cutoff':cutoff.strftime('%Y-%m'),
        'k_diagnostic':model.k_diagnostic,'historical_label_metrics':met,
        'old_k5_historical_metrics_for_reference':old_metric,
        'real_test_no_labels_quality':pred['test'].qa_signal.value_counts().to_dict(),
        'real_test_action':pred['test'].operational_gate.value_counts().to_dict(),
        'real_test_accuracy':None,
        'reserved_synthetic_200_examined':False,
        'commercially_validated':False,
        'model_m3_warning':'Ne pas utiliser les scores M2 calculés au 2026-10 dans un backtest M3 en 2024/2025.',
        'model_score_is_probability':False,
        'limits':['30 labels historiques déjà impliqués dans la conception antérieure',
                  '23 concepts réels sans références indépendantes',
                  'Règles de QA et A_REVOIR non calibrées',
                  'Indices Google Trends rétrospectivement normalisés'],
        'utc':datetime.now(timezone.utc).isoformat()
    }

    # Créer les fichiers à la fin uniquement, sans écrasement des anciens runs.
    run.mkdir(parents=True,exist_ok=False)
    for name in ('01_train','02_test','03_validation','04_qualite','05_interface_m3'):
        (run/name).mkdir()
    model_path=run/'01_train'/'modele_entraine.joblib'
    joblib.dump({'model':model,'version':'M2_V4_VIERGE_PUIS_ENTRAINE',
                 'candidate':'K2_94M','policy_version':'V3_1_FIXED_SCORE_K2',
                 'cutoff_trained':cutoff.strftime('%Y-%m'),
                 'feature_columns':FEATURE_COLUMNS,
                 'input_schema':['topic_id','country_iso2','period_start','value'],
                 'trained_topic_ids':sorted(train_ids),
                 'source_sha256':base.sha256(base.COPIED_ARCHIVE/base.SPLITS['train'])},model_path)
    write_csv(run/'01_train'/'features_train.csv',tr)
    write_csv(run/'01_train'/'predictions_train.csv',pred['train'])
    write_csv(run/'02_test'/'predictions_test_sans_labels.csv',pred['test'])
    write_csv(run/'03_validation'/'predictions_validation_historique_30.csv',compared)
    write_csv(run/'03_validation'/'matrice_confusion_30.csv',cm)
    write_csv(run/'03_validation'/'metriques_par_classe.csv',per_class)
    write_csv(run/'03_validation'/'desaccords.csv',errs)
    write_json(run/'03_validation'/'metriques_validation_historique_30.json',met)
    write_csv(run/'04_qualite'/'diagnostic_qualite_test_23.csv',qa['test'])
    write_csv(run/'04_qualite'/'diagnostic_qualite_validation_30.csv',qa['validation'])

    # Interface M3 descriptive au 2026-10 uniquement. Pas un label prédictif passé.
    m3=pred['test'][['topic_id','cutoff','classification','score_orientation_non_calibre',
                    'decision_status','profil_temporel','n_countries','qa_signal','operational_gate']].copy()
    m3=m3.rename(columns={'cutoff':'as_of_month','classification':'m2_classification',
                          'score_orientation_non_calibre':'m2_orientation_score_non_calibre',
                          'decision_status':'m2_decision_status',
                          'profil_temporel':'m2_profil_temporel'})
    m3.insert(1,'m2_model_run_id',runid)
    m3['score_is_probability']=False
    write_csv(run/'05_interface_m3'/'EXEMPLE_m2_metadata_test_23_ASOF_2026_10.csv',m3)
    summary['model_sha256']=base.sha256(model_path)
    write_json(run/'rapport_candidat.json',summary)
    print(json.dumps({
        'status':'CANDIDAT_K2_AUDITE_SANS_RESERVE',
        'directory':str(run),'model_sha256':summary['model_sha256'],
        'separation_train_test_validation':'OK',
        'k':2,'train_topics':94,'test_topics':23,'historical_validation_topics':30,
        'historical_accuracy':met['accuracy_agreement_with_provisional_reference'],
        'historical_f1_macro':met['f1_macro'],
        'confusion_matrix':met['confusion_true_rows_predicted_columns'],
        'n_historical_disagreements':len(errs),
        'real_test_qa':summary['real_test_no_labels_quality'],
        'real_test_actions':summary['real_test_action'],
        'reserve_200_examined':False,'independent_real_accuracy':None,
        'commercially_validated':False,
    },indent=2,ensure_ascii=False))

if __name__=='__main__':main()
