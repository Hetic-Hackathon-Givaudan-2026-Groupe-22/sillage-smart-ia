#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TRAIN-only grouped-CV ablation: V3 feature set versus M2-inspired as-of proxies.

No M2 model outputs as historical predictors, NO synthetic train, NO VAL30
used for fit or model selection, NO TEST23 read. Preserve trained V3 artifact.
"""
from __future__ import annotations
import argparse,json,sys
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.metrics import roc_auc_score,brier_score_loss

M3=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(M3/'optimisation_v3'/'src'))
import optimiser_v3 as v3

def m2_inspired_asof_features(X):
    z=np.asarray(X,dtype=np.float64)[:,0,:]*100
    recent=z[:,-12:];previous=z[:,-24:-12];short=z[:,-6:]
    mean12=recent.mean(1);med12=np.median(recent,axis=1)
    med24=np.median(z,axis=1)
    std12=recent.std(1); std24=z.std(1)
    def div(x,y):return np.asarray(x)/(1+np.asarray(y))
    burst=((recent.max(1)-med12)/(1+med12))
    top3=np.sort(recent,axis=1)[:,-3:].sum(1)
    changes=np.diff(recent,axis=1)
    signs=np.sign(changes)
    reversal=((signs[:,1:]*signs[:,:-1])<0).mean(1)
    lag_a=z[:,:12]-z[:,:12].mean(1,keepdims=True)
    lag_b=z[:,12:]-z[:,12:].mean(1,keepdims=True)
    corr=(lag_a*lag_b).sum(1)/np.maximum((np.square(lag_a).sum(1)*np.square(lag_b).sum(1))**.5,1e-8)
    above=(recent>=med12[:,None]*1.3)
    extreme=(recent>=np.maximum(5,med12[:,None]+2*std12[:,None]))
    recent_max=np.maximum.accumulate(recent,axis=1)
    drawdown=np.max(recent_max-recent,axis=1)
    slope3=recent[:,-3:].mean(1)-recent[:,-6:-3].mean(1)
    slope6=recent[:,-6:].mean(1)-recent[:,-12:-6].mean(1)
    Xf=pd.DataFrame({
       'm2proxy_burst_ratio_last12':burst,
       'm2proxy_peak_concentration_3of12':top3/(1+recent.sum(1)),
       'm2proxy_peak_recession12':div(drawdown,1+recent.max(1)),
       'm2proxy_number_extreme_months12':extreme.sum(1),
       'm2proxy_volatility_relative12':div(std12,mean12),
       'm2proxy_regime_shift_last12_vs_prev12':div(mean12-previous.mean(1),std24),
       'm2proxy_positive_fraction_above_med12':above.mean(1),
       'm2proxy_direction_reversals12':reversal,
       'm2proxy_year_lag_similarity':corr,
       'm2proxy_momentum_conflict':(slope3*slope6<0).astype(float),
       'm2proxy_weak_low_signal':(recent<=2).mean(1),
       'm2proxy_median12_vs_median24':div(med12-med24,std24)
    })
    if not np.isfinite(Xf.to_numpy(float)).all():raise ValueError('NaN/Inf in as-of extras')
    return Xf

def run(args):
    if args.out.exists():raise ValueError(f'No overwrite allowed: {args.out}')
    loaded,manifest,h=v3.v2.load_phase1(args.phase1)
    if manifest.get('test_labels_exported') or manifest.get('test_predictions_computed'):
        raise ValueError('TEST opened: STOP')
    tr=loaded['train'];mask=tr['qa'];md=tr['md'].loc[mask].reset_index(drop=True)
    y=tr['labels'][mask]
    groups=md.topic_id.to_numpy(str)
    base=v3.asof_features(tr['X'][mask],md)
    extra=m2_inspired_asof_features(tr['X'][mask]); full=pd.concat([base,extra],axis=1)
    if len(set(groups))<60 or set(y)!={0,1}:raise ValueError('Train split bad')
    results=[];preds=[]
    for seed in args.seeds:
        cv=StratifiedGroupKFold(n_splits=4,shuffle=True,random_state=seed)
        folds=list(cv.split(base,y,groups))
        probs={k:np.full(len(y),np.nan) for k in ('V3_ASOF_BASE','V3_PLUS_M2_PROXY_ASOF')}
        for fold,(it,iv) in enumerate(folds):
            if set(groups[it])&set(groups[iv]):raise ValueError('Topic group leakage')
            for name,A in (('V3_ASOF_BASE',base),('V3_PLUS_M2_PROXY_ASOF',full)):
                clf=v3.make_model('HGB_15')
                clf.fit(A.iloc[it],y[it]);probs[name][iv]=clf.predict_proba(A.iloc[iv])[:,1]
        for name,p in probs.items():
            if not np.isfinite(p).all():raise ValueError('Incomplete OOF')
            threshold={'lower':.375,'upper':.90} # Frozen V3 gates, diagnostic only
            gates=v3.gate(p,np.ones(len(y),dtype=bool),threshold)
            metrics=v3.metric_summary(y,p,np.ones(len(y),dtype=bool),gates)
            row={'seed':seed,'configuration':name,'n_train_quality_eligible':len(y),
                 'n_train_concepts_quality_eligible':len(set(groups)),
                 'auc_oof_train':float(roc_auc_score(y,p)),
                 'brier_oof_train_uncalibrated':float(brier_score_loss(y,p)),
                 'coverage_oof_train':metrics['coverage_of_quality_eligible'],
                 'precision_pred_persistence_oof_train':metrics['precision_persistence_accepted'],
                 'precision_pred_fade_oof_train':metrics['precision_essoufflement_accepted'],
                 'balanced_accuracy_accepted_oof_train':metrics.get('balanced_accuracy_accepted')}
            results.append(row)
            preds.append(pd.DataFrame({'topic_id':groups,'country_iso2':md.country_iso2,
                 'as_of_month':md.as_of_month,'label_proxy_REAL_future':y,
                 'seed':seed,'configuration':name,'oof_score_uncalibrated':p,'oof_gate':gates}))
    comparison=pd.DataFrame(results)
    args.out.mkdir(parents=True,exist_ok=False)
    comparison.to_csv(args.out/'ablation_train_grouped_cv.csv',index=False,encoding='utf-8-sig')
    pd.concat(preds).to_csv(args.out/'ablation_train_grouped_oof_predictions.csv',index=False,encoding='utf-8-sig')
    concise={'status':'TRAIN_94_REAL_GROUPCV_M2_INSPIRED_ASOF_ABLATION_ONLY',
       'train_concepts_total':94,'train_quality_eligible_windows':int(mask.sum()),
       'train_quality_eligible_topics':len(set(groups)),
       'validation30_inspected_in_ablation':False,'test23_opened':False,
       'm2_frozen_model_called':False,'m2_historical_classifier_injected':False,
       'synthetic_samples_used':0,'model_v3_weights_changed':False,
       'feature_engineering':'12 additional trend-shape proxies computed strictly from preceding 24 relative GT months',
       'cv':'4-fold stratified grouped by topic; seeds %s'%list(args.seeds),
       'selection':'NOT SELECTED. Interpret as TRAIN-only feature ablation; no new model frozen.',
       'results':results,'warning':'GT normalization retrospective. Do NOT report as independent business accuracy; TRAIN group-CV estimates can overstate performance.'}
    (args.out/'rapport_ablation_train.json').write_text(json.dumps(concise,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'status':concise['status'],'results':results},ensure_ascii=False,indent=2),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--phase1',type=Path,default=M3/'runs'/'phase1_gt150_w24_001')
    p.add_argument('--seeds',type=int,nargs='+',default=[42,2026])
    p.add_argument('--out',type=Path,required=True)
    run(p.parse_args())
