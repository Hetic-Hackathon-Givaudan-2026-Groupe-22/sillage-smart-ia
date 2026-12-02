#!/usr/bin/env python3
"""Evaluation synthetique SILLAGE M2 V4 sur modele REAL deja entraine.

NE FIT JAMAIS M2. Les etiquettes de synthese ne representent pas une verite
metier du monde reel. La reserve est verrouillee par empreinte de modele.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, balanced_accuracy_score, confusion_matrix, f1_score, precision_recall_fscore_support

THIS=Path(__file__).resolve().parent
V4=THIS.parent
DEFAULT_DATA=THIS/'jeu_synthetique_600_v1'
EVALUATIONS=THIS/'evaluations'


def sha256(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()


def file_paths(split, data):
    if split=='developpement':
        base=data/'data'/'developpement_400'
        return (base/'series_m2_developpement_400.csv',base/'labels_developpement_400.csv',
                base/'scenarios_developpement_400.csv',base/'FUTUR_SIMULE_12M_developpement.csv')
    if split=='reserve':
        base=data/'data'/'reserve_200'
        return (base/'series_m2_reserve_200.csv',base/'NE_PAS_OUVRIR_AVANT_GEL_labels_reserve_200.csv',
                base/'NE_PAS_OUVRIR_AVANT_GEL_scenarios_reserve_200.csv',base/'NE_PAS_OUVRIR_AVANT_GEL_futur_simule_12M_reserve.csv')
    raise ValueError(split)


def model_file(run_id):
    if not run_id or not all(c.isalnum() or c in '_-' for c in run_id):
        raise ValueError('run-id invalide')
    return V4/'runs'/run_id/'01_train'/'modele_entraine.joblib'


def get_model(run_id):
    p=model_file(run_id)
    if not p.is_file():raise FileNotFoundError(f'Modele entraine absent : {p}')
    sys.path.insert(0,str(V4))  # classe joblib src.m2_model sur le PC de l'utilisateur
    obj=joblib.load(p)
    model=obj['model']
    if not getattr(model,'is_fitted',False):raise ValueError('Modele non entraine')
    return model,p


def ensure_original_hash(data):
    manifest=json.loads((data/'manifest_sha256.json').read_text(encoding='utf-8'))
    for rel,d in manifest['files'].items():
        p=data/rel
        if not p.is_file() or sha256(p)!=d['sha256']:
            raise ValueError(f'Empreinte differentielle : {p}')
    return manifest


def freeze(args):
    model,p=get_model(args.run_id)
    manifest=ensure_original_hash(args.data)
    EVALUATIONS.mkdir(parents=True,exist_ok=True)
    target=EVALUATIONS/f'GEL_{args.run_id}.json'
    if target.exists(): raise FileExistsError(f'Refus de remplacer un gel existant : {target}')
    info={'run_id':args.run_id,'model_sha256':sha256(p),'dataset_sha256_manifest':sha256(args.data/'manifest_sha256.json'),
          'generator_version':manifest['generator_version'],
          'created_utc':datetime.now(timezone.utc).isoformat(),
          'meaning':'Le modele est fige AVANT ouverture des labels reserves; aucun refit permis'}
    target.write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'status':'GEL_OK','path':str(target),'model_sha256':info['model_sha256']},ensure_ascii=False,indent=2))


def future_indicator(raw, fut):
    # Hindsight only: diagnostic future, never enters model predictions.
    recent=raw[raw['period_start']>='2025-11-01'].groupby(['topic_id','country_iso2']).value.mean().rename('last_12m')
    future=fut.groupby(['topic_id','country_iso2']).simulated_future_index.mean().rename('next_12m')
    paired=pd.concat([recent,future],axis=1).dropna()
    paired['relative_future_to_past']=paired.next_12m/paired.last_12m.clip(lower=5)
    return paired.groupby(level=0).relative_future_to_past.median().rename('median_future_12m_to_last_12m_ratio').reset_index()


def evaluate(args):
    if args.split=='reserve':
        gel=EVALUATIONS/f'GEL_{args.run_id}.json'
        if not gel.is_file():raise ValueError('Reserve bloquee : lancer freeze --run-id AVANT evaluation de la reserve')
        frozen=json.loads(gel.read_text(encoding='utf-8'))
        if frozen['model_sha256']!=sha256(model_file(args.run_id)):
            raise ValueError('Le modele a change depuis son gel : comparaison interdite')
        if frozen['dataset_sha256_manifest']!=sha256(args.data/'manifest_sha256.json'):
            raise ValueError('La base a change depuis le gel')
    manifest=ensure_original_hash(args.data)
    series_path, labels_path, scenarios_path, future_path=file_paths(args.split,args.data)
    sys.path.insert(0,str(V4))
    from src.m2_model import normalize_input, extract_features
    # Model trained on REAL train 94. No fit() anywhere in this script.
    model,mp=get_model(args.run_id)
    raw=pd.read_csv(series_path,low_memory=False,encoding='utf-8-sig')
    if 'is_synthetic' not in raw or not raw.is_synthetic.astype(str).str.lower().eq('true').all():
        raise ValueError('L\'entree doit etre explicitement synthetique')
    nrows=len(raw)
    clean=normalize_input(raw,reject_synthetic=False)
    feat,audit=extract_features(clean)
    labels=pd.read_csv(labels_path,encoding='utf-8-sig')
    scenarios=pd.read_csv(scenarios_path,encoding='utf-8-sig')
    future=pd.read_csv(future_path,encoding='utf-8-sig')
    if labels.topic_id.duplicated().any():raise ValueError('labels dupliques')
    if len(labels)!=len(feat) or set(labels.topic_id)!=set(feat.topic_id):
        raise ValueError('Incoherence labels / topics admissibles (ne pas ignorer les exclus)')
    if clean.groupby(['topic_id','country_iso2']).size().ne(94).any():
        raise ValueError('Séries incomplètes : attendu 94 mois')
    prediction=model.predict(feat)
    join=prediction.merge(labels[['topic_id','label']],on='topic_id',validate='one_to_one')
    join=join.merge(scenarios[['topic_id','scenario_family']],on='topic_id',validate='one_to_one')
    join=join.merge(future_indicator(raw,future),on='topic_id',how='left',validate='one_to_one')
    labeled=join[join.label.isin(['buzz','tendance'])].copy()
    undecidable=join[join.label=='indetermine'].copy()
    if len(labeled)+len(undecidable)!=len(join):raise ValueError('Label inconnu')
    y=labeled.label.to_numpy();pred=labeled.classification.to_numpy()
    order=['buzz','tendance']
    matrix=confusion_matrix(y,pred,labels=order)
    p,r,f,s=precision_recall_fscore_support(y,pred,labels=order,zero_division=0)
    # Representative baseline: a single observed feature, not labels by construction.
    naive=np.where(labeled.med_active_fraction.to_numpy(float)>=.50,'tendance','buzz')
    by_family=[]
    for family,g in join.groupby('scenario_family'):
        sc={'scenario_family':family,'n':int(len(g)),
            'expected_label':g.label.iloc[0],
            'model_A_REVOIR':int(g.decision_status.eq('A_REVOIR').sum()),
            'model_tendance':int(g.classification.eq('tendance').sum()),
            'model_buzz':int(g.classification.eq('buzz').sum()),
            'median_future_ratio':float(g.median_future_12m_to_last_12m_ratio.median())}
        if sc['expected_label']!='indetermine':
            sc['correct_n']=int(g.classification.eq(g.label).sum())
            sc['accuracy_scenario']=float(g.classification.eq(g.label).mean())
        else:
            sc['correct_n']=None;sc['accuracy_scenario']=None
        by_family.append(sc)
    out=EVALUATIONS/f'{args.run_id}_{args.split}_{args.experiment_id}'
    if out.exists():raise FileExistsError(f'Refus d\'ecraser les resultats : {out}')
    out.mkdir(parents=True,exist_ok=False)
    join.to_csv(out/'diagnostics_par_concept.csv',index=False,encoding='utf-8-sig')
    pd.DataFrame(by_family).to_csv(out/'analyse_par_scenario.csv',index=False,encoding='utf-8-sig')
    pd.DataFrame(matrix,index=['reel_buzz','reel_tendance'],columns=['predit_buzz','predit_tendance']).to_csv(out/'matrice_confusion.csv',encoding='utf-8-sig')
    audit.to_csv(out/'audit_features.csv',index=False,encoding='utf-8-sig')
    failures=labeled.loc[labeled.classification!=labeled.label]
    failures.to_csv(out/'erreurs_individuelles.csv',index=False,encoding='utf-8-sig')
    undecidable.to_csv(out/'cas_indetermines_non_comptes_comme_erreurs.csv',index=False,encoding='utf-8-sig')
    metrics={
        'status':'SYNTHETIC_EVALUATION_COMPLETED',
        'not_real_world_validation':True,
        'split':args.split,'model_run_id':args.run_id,
        'model_sha256':sha256(mp),'source_csv_sha256':sha256(series_path),
        'n_observations':nrows,'n_topics':int(len(join)),
        'n_labeled':len(labeled),'n_indeterminate_excluded_from_accuracy':len(undecidable),
        'class_order':order,'matrix_true_rows_predicted_cols':matrix.tolist(),
        'accuracy_synthetic_labeled_only':float(accuracy_score(y,pred)),
        'balanced_accuracy_synthetic_labeled_only':float(balanced_accuracy_score(y,pred)),
        'f1_macro_synthetic_labeled_only':float(f1_score(y,pred,labels=order,average='macro')),
        'baseline_active_fraction_0_5_accuracy':float(accuracy_score(y,naive)),
        'by_class':{order[i]:{'precision':float(p[i]),'recall':float(r[i]),'f1':float(f[i]),'support':int(s[i])}
                        for i in range(len(order))},
        'n_flawed_classifications_on_synthetic':len(failures),
        'false_negative_tendance':int(matrix[1,0]),
        'false_positive_tendance':int(matrix[0,1]),
        'n_flagged_labeled':int(labeled.decision_status.eq('A_REVOIR').sum()),
        'n_flagged_indeterminate':int(undecidable.decision_status.eq('A_REVOIR').sum()),
        'n_indeterminate_not_flagged':int(undecidable.decision_status.ne('A_REVOIR').sum()),
        'future_ratio_is_not_independent_label':True,
        'model_refit':False,
        'warning':'Accuracy synthetic only; cannot claim product accuracy or independent real-world truth.'
    }
    (out/'resultats.json').write_text(json.dumps(metrics,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'output':str(out),**metrics},ensure_ascii=False,indent=2))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest='cmd',required=True)
    fr=sub.add_parser('freeze',help='Sceller le hash du modele avant ouverture du reserve 200')
    fr.add_argument('--run-id',default='essai_001');fr.add_argument('--data',type=Path,default=DEFAULT_DATA)
    ev=sub.add_parser('evaluate',help='Evaluer la copie immuable du modele M2')
    ev.add_argument('--run-id',default='essai_001');ev.add_argument('--data',type=Path,default=DEFAULT_DATA)
    ev.add_argument('--split',choices=['developpement','reserve'],default='developpement')
    ev.add_argument('--experiment-id',default='audit_001')
    args=ap.parse_args()
    if args.cmd=='freeze':freeze(args)
    else:evaluate(args)

if __name__=='__main__':main()
