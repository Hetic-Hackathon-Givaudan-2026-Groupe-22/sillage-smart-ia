#!/usr/bin/env python3
"""M2 V4: ablation contrôlée K-Means (K=2..10) x fenêtre historique (24..94 mois).

FIT uniquement sur TRAIN réel 94, évaluation uniquement sur développement synthétique 400.
Ni model original essai_001 ni réserve synthétique 200 ni validation réelle ne sont lus/modifiés.
Tous les scores avec labels sont des résultats de développement synthétique uniquement.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import sys
from pathlib import Path
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.metrics import (adjusted_rand_score, accuracy_score, confusion_matrix,
                             f1_score, silhouette_score, precision_recall_fscore_support)
from sklearn.preprocessing import StandardScaler

HERE=Path(__file__).resolve().parent
V4=HERE.parents[1]
sys.path.insert(0,str(V4))
from src.m2_model import M2V4, normalize_input, extract_features, individual_score, FEATURE_COLUMNS
TRAIN=V4/'data/GT150_V32_FIGE/02_SPLITS/TRAIN_94_CONCEPTS_SANS_LABEL.csv'
DEV=V4/'validation_synthetique/jeu_synthetique_600_v1/data/developpement_400'
DEV_SERIES=DEV/'series_m2_developpement_400.csv'
DEV_LABELS=DEV/'labels_developpement_400.csv'
RESULTS=V4/'experiences/k_fenetres/results'


def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()


def read_features(path, window, synthetic):
    data=pd.read_csv(path,encoding='utf-8-sig',low_memory=False,
                     usecols=lambda c: c not in ('label','reference_label'))
    if not synthetic and 'is_synthetic' in data and not data.is_synthetic.astype(str).str.lower().eq('false').all():
        raise ValueError('TRAIN contient des données synthétiques')
    if synthetic and ('is_synthetic' not in data or not data.is_synthetic.astype(str).str.lower().eq('true').all()):
        raise ValueError('Développement synthétique non marqué')
    raw=normalize_input(data,reject_synthetic=not synthetic)
    # Chaque concept-pays conserve au maximum ses `window` dernières observations mensuelles.
    raw=raw.sort_values('date').groupby(['topic_id','country_iso2'],group_keys=False).tail(window)
    feats,audit=extract_features(raw)
    if len(feats) != (400 if synthetic else 94):
        raise AssertionError(f'Concepts inattendus: {len(feats)}')
    return feats


def fit_k(train, k, seed=42):
    if len(train)<k*2:
        raise ValueError('Pas assez de concepts pour k')
    sc=StandardScaler().fit(train[FEATURE_COLUMNS].to_numpy(dtype=float))
    z=sc.transform(train[FEATURE_COLUMNS].to_numpy(dtype=float))
    km=KMeans(n_clusters=k,n_init=20,random_state=seed).fit(z)
    counts=np.bincount(km.labels_,minlength=k)
    personal=individual_score(train)
    means={int(c):float(personal[km.labels_==c].mean()) for c in range(k)}
    m=M2V4(scaler=sc,kmeans=km,cluster_means=means,
           k_diagnostic={'chosen_k':k,'experimental_fixed_k':True})
    sil=float(silhouette_score(z,km.labels_)) if counts.min()>=2 else None
    return m, sil, int(counts.min())


def summarize(pred, reference):
    d=pred[['topic_id','classification','decision_status','score_orientation_non_calibre']].merge(
        reference, on='topic_id',validate='one_to_one')
    known=d[d.label.isin(['buzz','tendance'])].copy()
    ambiguous=d[d.label=='indetermine'].copy()
    if len(known)!=360 or len(ambiguous)!=40:
        raise AssertionError('La base synthétique développement doit contenir 360 labels binaires et 40 ambigus')
    y=known.label.to_numpy(); yp=known.classification.to_numpy()
    cm=confusion_matrix(y,yp,labels=['buzz','tendance'])
    flagged_known=int(known.decision_status.eq('A_REVOIR').sum())
    flagged_amb=int(ambiguous.decision_status.eq('A_REVOIR').sum())
    return {
        'accuracy_synth_dev':float(accuracy_score(y,yp)),
        'f1_macro_synth_dev':float(f1_score(y,yp,average='macro',labels=['buzz','tendance'])),
        'fn_tendance':int(cm[1,0]),'fp_tendance':int(cm[0,1]),
        'tp_tendance':int(cm[1,1]),'tn_buzz':int(cm[0,0]),
        'tendance_recall':float(cm[1,1]/(cm[1,1]+cm[1,0])),
        'flag_labeled_n':flagged_known,
        'flag_labeled_rate':flagged_known/360,
        'flag_indeterminate_n':flagged_amb,
        'flag_indeterminate_recall':flagged_amb/40,
        'indeterminate_missed':40-flagged_amb,
    },d


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--experiment-id',default='ablation_001')
    p.add_argument('--k',default='2,3,4,5,6,7,8,9,10')
    p.add_argument('--windows',default='24,36,48,60,94')
    args=p.parse_args()
    if not args.experiment_id.replace('_','').replace('-','').isalnum():
        raise ValueError('experiment-id invalide')
    ks=sorted(set(int(x) for x in args.k.split(',')))
    windows=sorted(set(int(x) for x in args.windows.split(',')))
    if not ks or any(k<2 or k>10 for k in ks):raise ValueError('K autorisé de 2 à 10')
    if not windows or any(w<24 or w>94 for w in windows):raise ValueError('Fenêtre autorisée de 24 à 94 mois')
    out=RESULTS/args.experiment_id
    if out.exists():raise FileExistsError(f'Pas d’écrasement: {out}')
    for f in (TRAIN,DEV_SERIES,DEV_LABELS):
        if not f.is_file():raise FileNotFoundError(f)
    # Charger les labels pour évaluer APRÈS entraînement de chaque modèle; jamais pour le fit.
    reference=pd.read_csv(DEV_LABELS,encoding='utf-8-sig')[['topic_id','label']]
    if reference.topic_id.duplicated().any():raise ValueError('Labels dupliqués')
    allresults=[];changes=[];baseline={};original={}
    for window in windows:
        print(f'\n=== Historique {window} mois ===',flush=True)
        tr=read_features(TRAIN,window,synthetic=False)
        dv=read_features(DEV_SERIES,window,synthetic=True)
        if set(tr.topic_id) & set(dv.topic_id):raise AssertionError('Train/dev contiennent des topics communs')
        for k in ks:
            model,sil,mincluster=fit_k(tr,k)
            pred=model.predict(dv)
            metrics,detail=summarize(pred,reference)
            result={'window_months':window,'k':k,'n_train':len(tr),'n_dev':len(dv),
                    'silhouette_train':sil,'min_cluster_train':mincluster,**metrics}
            allresults.append(result)
            if k==5 and window==94:
                baseline={r.topic_id:r.classification for r in pred.itertuples()}
            changes.append((window,k,pred[['topic_id','classification']].copy()))
            print(f'k={k:<2} acc={metrics["accuracy_synth_dev"]:.3f} FN={metrics["fn_tendance"]:<3} FP={metrics["fp_tendance"]:<3} '
                  f'indet_flags={metrics["flag_indeterminate_n"]:<2}/40 known_flags={metrics["flag_labeled_n"]}/360',flush=True)
    if not baseline:
        # Pas d'assertion de comparaison avec essai_001 si combinaison de référence non incluse.
        pass
    if baseline:
        for window,k,pred in changes:
            if window==94 and k==5:continue
            now={r.topic_id:r.classification for r in pred.itertuples()}
            for topic,old in baseline.items():
                if now[topic]!=old:
                    original.setdefault((window,k),[]).append(topic)
    out.mkdir(parents=True,exist_ok=False)
    df=pd.DataFrame(allresults).sort_values(['window_months','k'])
    df.to_csv(out/'comparaison_complete.csv',index=False,encoding='utf-8-sig')
    # Tableau de synthèse par scénario et métriques de référence; pas de choix automatique du vainqueur
    if baseline:
        with (out/'changements_par_combinaison.csv').open('x',encoding='utf-8-sig') as f:
            f.write('window_months,k,n_flips_vs_94m_k5,topic_ids\n')
            for (window,k),topics in sorted(original.items()):
                f.write(f'{window},{k},{len(topics)},"{";".join(topics)}"\n')
    info={
        'status':'EXPLORATION_DEV_SYNTHETIQUE',
        'labels_reels_ouverts':False,'reserve_200_ouverte':False,
        'fit_sur_train_reel_94_uniquement':True,'refit_du_modele_essai_001':False,
        'k_testes':ks,'fenetres_testees':windows,
        'train_sha256':digest(TRAIN),'developpement_sha256':digest(DEV_SERIES),
        'labels_dev_sha256':digest(DEV_LABELS),
        'important':'Changer K ou la fenêtre et réentraîner produit un modèle CANDIDAT, pas une modification du modèle de référence. '
                    'AUCUNE performance synthétique ne constitue une précision commerciale.',
        'time_utc':datetime.now(timezone.utc).isoformat()
    }
    (out/'protocole.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf-8')
    print('\n=== CLASSEMENT EXPLORATOIRE (NE PAS CONSIDERER COMME VALIDATION) ===',flush=True)
    print(df.sort_values(['f1_macro_synth_dev','fn_tendance','flag_indeterminate_recall'],ascending=[False,True,False]).head(12).to_string(index=False),flush=True)
    print('\nRésultats sauvegardés:',out,flush=True)

if __name__=='__main__':main()
