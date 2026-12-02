#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Audit of V3 prior development validation only. Never opens held-out TEST23."""
from __future__ import annotations
import argparse,json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score, brier_score_loss

def require(c,why):
    if not c:raise ValueError(why)

def overview(df):
    q=df.loc[df.quality_eligible.astype(bool)]
    issued=q.loc[q.decision_v3.isin(['PERSISTANCE_PROBABLE','ESSOUFFLEMENT_PROBABLE'])]
    positive=issued.loc[issued.decision_v3.eq('PERSISTANCE_PROBABLE')]
    negative=issued.loc[issued.decision_v3.eq('ESSOUFFLEMENT_PROBABLE')]
    yy=q['true_persistence_observed_6m_PROXY'].to_numpy(int)
    pp=q.score_v3_uncalibrated.to_numpy(float)
    return {'n_all':int(len(df)),'n_quality_eligible':int(len(q)),
       'n_accepted':int(len(issued)), 'coverage_quality_eligible':float(len(issued)/len(q)) if len(q) else None,
       'n_pred_persist':int(len(positive)),'n_pred_fade':int(len(negative)),
       'precision_pred_persist':float(positive.true_persistence_observed_6m_PROXY.eq(1).mean()) if len(positive) else None,
       'precision_pred_fade':float(negative.true_persistence_observed_6m_PROXY.eq(0).mean()) if len(negative) else None,
       'auc_quality_eligible':float(roc_auc_score(yy,pp)) if len(set(yy))==2 else None,
       'brier_quality_eligible_uncalibrated':float(brier_score_loss(yy,pp)) if len(q) else None}

def run(args):
    require(args.predictions.is_file() and args.report.is_file(),'Missing V3 development artifacts')
    require(not args.out.exists(),'Refusing to overwrite audit')
    r=json.loads(args.report.read_text(encoding='utf-8'))
    require(r['test_opened'] is False,'TEST access guard violated')
    require(r.get('validation_development_NOT_independent') is True,'Unexpected validation status')
    df=pd.read_csv(args.predictions,encoding='utf-8-sig')
    require(len(df)==744 and df.topic_id.nunique()==30,'Expected VAL30 744 real 6m windows')
    require(not df.duplicated(['topic_id','country_iso2','as_of_month']).any(),'Duplicate validation windows')
    require(df.true_persistence_observed_6m_PROXY.isin([0,1]).all(),'Invalid proxy truth')
    require(df.decision_v3.isin(['PERSISTANCE_PROBABLE','ESSOUFFLEMENT_PROBABLE','ABSTENTION_QUALITE','REVUE_INCERTITUDE']).all(),'Bad decision')
    require(((df.decision_v3=='ABSTENTION_QUALITE')==(~df.quality_eligible.astype(bool))).all(),'Quality gate inconsistency')
    overall=overview(df)
    per_market=[{'market':market,**overview(gg)} for market,gg in df.groupby('country_iso2')]
    per_topic=[{'topic_id':concept,**overview(gg)} for concept,gg in df.groupby('topic_id')]
    eligible=df.loc[df.quality_eligible.astype(bool)].copy()
    bins=[]
    for i in range(10):
        lo=i/10; hi=(i+1)/10
        g=eligible.loc[(eligible.score_v3_uncalibrated>=lo)&((eligible.score_v3_uncalibrated<=hi) if i==9 else (eligible.score_v3_uncalibrated<hi))]
        if len(g):
            bins.append({'bin_low':lo,'bin_high':hi,'n':len(g),'mean_uncalibrated_score':float(g.score_v3_uncalibrated.mean()),'observed_proxy_frequency':float(g.true_persistence_observed_6m_PROXY.mean())})
    ece=sum(b['n']*abs(b['mean_uncalibrated_score']-b['observed_proxy_frequency']) for b in bins)/len(eligible)
    grouped={t:g for t,g in df.groupby('topic_id')};topics=list(grouped)
    rng=np.random.default_rng(20261202)
    samples=[]
    for _ in range(500):
        picked=rng.choice(topics,size=len(topics),replace=True)
        bs=pd.concat([grouped[t] for t in picked],ignore_index=True)
        v=overview(bs)
        samples.append([np.nan if v['precision_pred_fade'] is None else v['precision_pred_fade'],v['coverage_quality_eligible']])
    arr=np.array(samples,dtype=float)
    ci={'fade_precision_95pct_cluster_bootstrap':np.nanpercentile(arr[:,0],[2.5,97.5]).tolist(),
        'coverage_95pct_cluster_bootstrap':np.nanpercentile(arr[:,1],[2.5,97.5]).tolist(),
        'resampling_unit':'topic_id','n_resamples':500,
        'warning':'Descriptive CI on repeatedly inspected development validation, not independent generalization evidence'}
    args.out.mkdir(parents=True,exist_ok=False)
    pd.DataFrame(per_market).to_csv(args.out/'validation_by_market_v31.csv',index=False,encoding='utf-8-sig')
    pd.DataFrame(per_topic).to_csv(args.out/'validation_by_topic_v31.csv',index=False,encoding='utf-8-sig')
    pd.DataFrame(bins).to_csv(args.out/'reliability_bins_DEVELOPMENT_NOT_CALIBRATED.csv',index=False,encoding='utf-8-sig')
    # Flag specific failure patterns for discussion rather than optimizing on validation.
    minority=df.loc[(df.quality_eligible)&(df.decision_v3=='ESSOUFFLEMENT_PROBABLE')].copy()
    minority['prediction_correct']=minority.true_persistence_observed_6m_PROXY.eq(0)
    minority.to_csv(args.out/'fading_validation_cases_for_review.csv',index=False,encoding='utf-8-sig')
    output={'status':'M3_V31_DEV_VALIDATION_AUDIT_REAL_GT150_NO_REFIT','n_topics':30,
            'overall':overall,'per_market':per_market,'confidence_calibrated':False,
            'ece_descriptive_against_PROXY_NOT_CALIBRATION_CERTIFICATE':float(ece),
            'cluster_bootstrap_descriptive':ci,
            'warnings':['Only previously inspected VAL30, NOT independent TEST',
                       'Proxy labels derive from GT search relative index, not business durability',
                       'Repeated overlapping windows and uneven market/topic coverage',
                       'Country-normalization retrospective; no genuine prospective as-of snapshots',
                       'No synthetic data or test targets used']}
    (args.out/'rapport_audit_validation_v31.json').write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:output[k] for k in ['status','overall','ece_descriptive_against_PROXY_NOT_CALIBRATION_CERTIFICATE','cluster_bootstrap_descriptive']},ensure_ascii=False,indent=2))

if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--predictions',type=Path,required=True)
    a.add_argument('--report',type=Path,required=True)
    a.add_argument('--out',type=Path,required=True)
    run(a.parse_args())
