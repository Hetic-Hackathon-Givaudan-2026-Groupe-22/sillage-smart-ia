#!/usr/bin/env python3
"""M2 V4.1 : diagnostic des biais de revue, sans fit, ni labels TEST, ni reserve 200.

Installation : copier dans SILLAGE_M2_V4/v41/tools/
Commande : py -3.12 SILLAGE_M2_V4/v41/tools/diagnostiquer_decalage_train_synthetique_v41.py --run-id v41_dev_001
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

V4 = Path(__file__).resolve().parents[2]
V41 = V4 / 'v41'
sys.path.insert(0, str(V41))
import run_v41 as m2


EXPL = 'CLASSIFICATION_EXPLOITABLE_SOUS_RESERVE_VALIDATION_METIER'

def pct(v):
    z = pd.to_numeric(v, errors='coerce').dropna()
    return {f'p{q}': round(float(z.quantile(q/100)), 5) for q in (5,25,50,75,95)}


def summarize(name, d, threshold):
    gate = d['operational_gate']
    risk = d['risque_ambiguite_synthetique_non_calibre']
    return {
        'population': name, 'n_topics': int(d.topic_id.nunique()),
        'n_reviewed': int(gate.ne(EXPL).sum()),
        'review_rate': round(float(gate.ne(EXPL).mean()), 5),
        'n_qa_abstain': int(gate.eq('ABSTENTION_QUALITE').sum()),
        'n_ambiguity_risk_above_threshold': int(risk.ge(threshold).sum()),
        'risk_threshold': float(threshold),
        'risk_noncalibrated_quantiles': pct(risk)
    }


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--run-id', default='v41_dev_001')
    ap.add_argument('--out',type=Path,default=None)
    args=ap.parse_args()
    run = V41/'runs'/args.run_id
    model,model_file=m2.load_artifact(args.run_id)
    m2.legacy.verify_topic_disjoint()
    train,train_path=m2.legacy.read_split('train',with_labels=False)
    # TEST: uniquement les prédictions déjà existantes, jamais les labels, ni les graphes d'annotation.
    test_file=run/'03_test_reel_23'/'predictions_sans_labels.csv'
    dev_file=run/'02_developpement_synth_400'/'predictions_developpement.csv'
    test=pd.read_csv(test_file,encoding='utf-8-sig')
    dev=pd.read_csv(dev_file,encoding='utf-8-sig')
    if len(set(train.topic_id))!=94 or test.topic_id.nunique()!=23 or dev.topic_id.nunique()!=400:
        raise ValueError('Populations inattendues')
    # Le modèle pré-existant, déjà fit, est utilisé en prédiction uniquement sur TRAIN.
    train_pred,_=m2.predict_all(model['classifier'], model['ambiguity_detector'],
                                model['ambiguity_threshold'],m2.normalize_input(train))
    th=float(model['ambiguity_threshold'])
    groups={'train_reel_94':train_pred,'test_reel_23':test,
            'dev_synth_400_fullfit':dev}
    summary=[summarize(k,v,th) for k,v in groups.items()]
    if 'oof_ambiguite_synthetique' in dev.columns:
        summary.append({'population':'dev_synth_400_OOF_risque_only',
                        'n_topics':400,
                        'n_ambiguity_risk_above_threshold':int(dev.oof_ambiguite_synthetique.ge(th).sum()),
                        'risk_threshold':th,
                        'risk_noncalibrated_quantiles':pct(dev.oof_ambiguite_synthetique),
                        'note':'OOF non strictement comparable avec scores fullfit réels'})
    # Distribution des indicateurs par population, sans utiliser aucun label ni target futur.
    rows=[]
    for feature in m2.AMBIGUITY_FEATURES:
        reference=dev[feature].astype(float)
        q05,q95=reference.quantile([.05,.95]).tolist()
        for name,d in groups.items():
            v=d[feature].astype(float)
            rows.append({'feature':feature,'population':name,
                         'p05_dev_synth':round(float(q05),6),'p95_dev_synth':round(float(q95),6),
                         'median_observed':round(float(v.median()),6),
                         'fraction_outside_dev_5_95':round(float(((v<q05)|(v>q95)).mean()),5)})
    shift=pd.DataFrame(rows)
    out=args.out or V41/'audits'/f'decalage_train_synth_{args.run_id}_v1'
    if out.exists():raise FileExistsError('Refus ecrasement: '+str(out))
    out.mkdir(parents=True,exist_ok=False)
    with (out/'comparaison_population.json').open('x',encoding='utf-8') as f:
        json.dump({'status':'AUDIT_LECTURE_SEULE_SANS_RESERVE',
                   'model_sha256':m2.shasum(model_file),
                   'train_csv_sha256':m2.shasum(train_path),
                   'populations':summary,
                   'caveats':['Le test réel n\'a pas de labels indépendants',
                              'Ne pas optimiser les seuils sur les 23 TEST',
                              'OOF synthétique et prédictions réelles full-fit non strictement comparables',
                              'Cette analyse mesure un décalage de distribution, pas l\'accuracy',
                              'Aucun fichier de réserve 200 n\'a été consulté']}, f, ensure_ascii=False,indent=2)
    shift.to_csv(out/'indicateurs_decalage_population.csv',index=False,encoding='utf-8-sig')
    print('=== TAUX DE REVUE PAR POPULATION ===')
    for x in summary:
        print(json.dumps(x,ensure_ascii=False))
    print('\n=== INDICATEURS LES PLUS DECALÉS TRAIN REEL vs DEV SYNTH ===')
    print(shift[shift.population.eq('train_reel_94')].sort_values('fraction_outside_dev_5_95',ascending=False).head(10).to_string(index=False))
    print('\nAudit :',out)
    print('M2 inchangé; aucun fit; aucun label TEST ou réserve 200 consulté')

if __name__=='__main__':main()
