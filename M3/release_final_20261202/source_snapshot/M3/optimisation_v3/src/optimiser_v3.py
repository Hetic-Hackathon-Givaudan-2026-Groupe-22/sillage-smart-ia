#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M3 V3 candidate -- real GT150 only, topic-group CV, no M2 refit and no TEST.

Does NOT overwrite M3 V1/V2, M2 or upstream. All feature engineering is
strictly based on the 24 observed months, country and as_of calendar month.
CV and thresholds chosen only using TRAIN_94 (concept groups).
Previously viewed VALIDATION_30 is a development diagnostic, NOT final test.
"""
from __future__ import annotations
import argparse, hashlib, json, os, sys
from pathlib import Path
from datetime import datetime, timezone
from collections import defaultdict
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import ExtraTreesClassifier, HistGradientBoostingClassifier
from sklearn.metrics import (roc_auc_score, brier_score_loss, balanced_accuracy_score,
                             accuracy_score, confusion_matrix, precision_score, recall_score)
from sklearn.model_selection import StratifiedGroupKFold
import joblib

THIS=Path(__file__).resolve().parent
M3=THIS.parents[1]
DEFAULT_PHASE1=M3/'runs'/'phase1_gt150_w24_001'
DEFAULT_PREVIOUS=M3/'persistance_v2'/'pretrained'/'validation_predictions_real.csv'
V2_DIR=M3/'persistance_v2'/'src'
sys.path.insert(0,str(V2_DIR))
import persistence_v2 as v2
SHA_GT=v2.EXPECTED_SOURCE

def sha256(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
 return h.hexdigest()

def check(cond,why):
 if not cond: raise ValueError(why)

def asof_features(x,md):
 """No target, future observation, future-normalized statistic, or concept ID.
 Historical Google Trends normalization itself is retrospective; cannot fix
 that limitation without genuine as-of exports.
 """
 a=np.asarray(x,dtype=float)
 check(a.ndim==3 and a.shape[1:]==(1,24),'Expected (N,1,24)')
 xx=a[:,0,:]*100
 ff={}
 for w in (3,6,12,24):
  recent=xx[:,-w:]
  ff[f'mean_{w}']=recent.mean(1)
  ff[f'median_{w}']=np.median(recent,axis=1)
  ff[f'std_{w}']=recent.std(1)
  ff[f'low_index_fraction_{w}']=(recent<=1).mean(1)
  ff[f'max_{w}']=recent.max(1)
 for lag in (1,2,3,6,12,18):
  ff[f'delta_last_vs_{lag}']=xx[:,-1]-xx[:,-1-lag]
 for w in (3,6,12):
  i=np.arange(w,dtype=float)
  zz=xx[:,-w:]
  ff[f'slope_{w}']=((zz-zz.mean(1,keepdims=True))*(i-i.mean())).sum(1)/np.square(i-i.mean()).sum()
 ff['last_index']=xx[:,-1]
 ff['peak6_vs_previous6']=(xx[:,-6:].max(1))/(1+xx[:,-12:-6].max(1))
 ff['ma3_to_ma12']=xx[:,-3:].mean(1)/(1+xx[:,-12:].mean(1))
 ff['mean6_delta']=xx[:,-6:].mean(1)-xx[:,-12:-6].mean(1)
 ff['year_mean_delta']=xx[:,-12:].mean(1)-xx[:,:12].mean(1)
 ff['months_above_recent_ref_12']=(xx[:,-12:]>=np.median(xx[:,-3:],axis=1)[:,None]*.8).mean(1)
 ff['last3_above_med12']=(xx[:,-3:]>=np.median(xx[:,-12:],axis=1)[:,None]).mean(1)
 ff['max24_index_pos']=np.argmax(xx,axis=1)/23.
 month=pd.PeriodIndex(md.as_of_month,freq='M').month.to_numpy()
 ff['month_sin']=np.sin(2*np.pi*month/12)
 ff['month_cos']=np.cos(2*np.pi*month/12)
 cc=md.country_iso2.to_numpy(str)
 for country in ('FR','US','JP','KR','AE'):
  ff[f'market_{country}']=(cc==country).astype(float)
 out=pd.DataFrame(ff)
 check(np.isfinite(out.to_numpy(float)).all(),'NaN/Inf in as-of features')
 return out

def make_model(name):
 if name=='LR_C0.1':
  from sklearn.pipeline import make_pipeline
  return make_pipeline(StandardScaler(),LogisticRegression(C=.1,max_iter=1500,class_weight='balanced',random_state=42))
 if name=='HGB_7':return HistGradientBoostingClassifier(max_leaf_nodes=7,min_samples_leaf=80,max_iter=150,l2_regularization=3.,learning_rate=.04,early_stopping=False,random_state=42)
 if name=='HGB_15':return HistGradientBoostingClassifier(max_leaf_nodes=15,min_samples_leaf=80,max_iter=130,l2_regularization=5.,learning_rate=.035,early_stopping=False,random_state=42)
 if name=='HGB_15_NO_MARKET':return HistGradientBoostingClassifier(max_leaf_nodes=15,min_samples_leaf=80,max_iter=130,l2_regularization=5.,learning_rate=.035,early_stopping=False,random_state=42)
 if name=='EXTRA_100':return ExtraTreesClassifier(n_estimators=100,min_samples_leaf=20,max_features=.7,n_jobs=2,class_weight='balanced',random_state=42)
 raise ValueError(name)

CANDIDATES=['LR_C0.1','HGB_7','HGB_15','HGB_15_NO_MARKET','EXTRA_100']
CV_SEEDS=(42,2026)

def choose_columns(name,columns):
 return [c for c in columns if not(name.endswith('_NO_MARKET') and c.startswith('market_'))]

def auc(y,p): return float(roc_auc_score(y,p)) if len(np.unique(y))==2 else None

def oof_fit(A,y,groups,cols,name,seed):
 oo=np.full(len(y),np.nan,dtype=float)
 ss=StratifiedGroupKFold(n_splits=4,random_state=seed,shuffle=True)
 cv=list(ss.split(A,y,groups))
 for i,(tr,va) in enumerate(cv):
  check(not(set(groups[tr])&set(groups[va])),'Topic-level leakage inside cross validation')
  check(len(set(y[tr]))==2 and len(set(y[va]))==2,'Class missing in group CV fold')
  model=make_model(name)
  model.fit(A.iloc[tr][cols],y[tr]);oo[va]=model.predict_proba(A.iloc[va][cols])[:,1]
 check(np.isfinite(oo).all(),'OOF incomplete')
 return oo

def select_thresholds(y,p):
 """Train-only OOF: seek at least 0.80 precision in EACH issued class,
 >=0.85 balanced accuracy and 20% overall coverage; prefer max coverage.
 Optimistic OOF estimates because SAME OOF chooses thresholds; no TEST use.
 """
 options=[]
 for lo in np.round(np.arange(.10,.601,.025),3):
  for hi in np.round(np.arange(.45,.951,.025),3):
   if hi<=lo+.10:continue
   neg=p<=lo; pos=p>=hi; accepted=neg|pos
   if accepted.mean()<.20 or neg.sum()<30 or pos.sum()<100:continue
   precision_neg=float((y[neg]==0).mean())
   precision_pos=float((y[pos]==1).mean())
   ba=float(balanced_accuracy_score(y[accepted],pos[accepted].astype(int)))
   if min(precision_neg,precision_pos)>=.80 and ba>=.85:
    options.append({'lower':float(lo),'upper':float(hi),'coverage':float(accepted.mean()),
                    'precision_essoufflement':precision_neg,'precision_persistence':precision_pos,
                    'balanced_accuracy_accepted':ba,'n_essoufflement':int(neg.sum()),'n_persistence':int(pos.sum())})
 if options:
  options.sort(key=lambda t:(t['coverage'],min(t['precision_essoufflement'],t['precision_persistence'])),reverse=True)
  return options[0],'TRAIN_OOF_SELECTED_OPTMISTIC_ESTIMATES'
 # conservative fallback not tuned on VAL
 return {'lower':.20,'upper':.90,'coverage':None,'precision_essoufflement':None,'precision_persistence':None},'FALLBACK_CONSERVATIVE_TRAIN_OOF_GOALS_UNMET'

def gate(p,qa,th):
 p=np.asarray(p,float);qa=np.asarray(qa,bool)
 return np.where(~qa,'ABSTENTION_QUALITE',np.where(p<=th['lower'],'ESSOUFFLEMENT_PROBABLE',
        np.where(p>=th['upper'],'PERSISTANCE_PROBABLE','REVUE_INCERTITUDE')))

def metric_summary(y,p,qa,gates):
 acc=qa & np.isin(gates,['ESSOUFFLEMENT_PROBABLE','PERSISTANCE_PROBABLE'])
 out={'n_all':int(len(y)),'n_quality_eligible':int(qa.sum()),
      'n_quality_abstention':int((~qa).sum()),'n_accepted':int(acc.sum()),
      'coverage_of_quality_eligible':float(acc.sum()/qa.sum()),
      'n_review_uncertainty':int((gates=='REVUE_INCERTITUDE').sum()),
      'n_pred_persistence':int((gates=='PERSISTANCE_PROBABLE').sum()),
      'n_pred_essoufflement':int((gates=='ESSOUFFLEMENT_PROBABLE').sum()),
      'roc_auc_eligible':auc(y[qa],p[qa]),
      'brier_eligible':float(brier_score_loss(y[qa],p[qa])),
      'positive_prevalence_eligible':float(y[qa].mean())}
 if acc.any():
  pred=(gates[acc]=='PERSISTANCE_PROBABLE').astype(int)
  yy=y[acc]
  out.update({'accuracy_accepted':float(accuracy_score(yy,pred)),
    'balanced_accuracy_accepted':float(balanced_accuracy_score(yy,pred)) if len(set(yy))==2 else None,
    'precision_persistence_accepted':float((yy[pred==1]==1).mean()) if (pred==1).sum() else None,
    'precision_essoufflement_accepted':float((yy[pred==0]==0).mean()) if (pred==0).sum() else None,
    'confusion_matrix_accepted_truth_rows_0_1':confusion_matrix(yy,pred,labels=[0,1]).tolist()})
 return out

def bootstrap_delta(md,y,qa,gates_new,gates_old,n_rep=1000):
 """Paired bootstrap resamples whole concepts; descriptive DEV CI only."""
 ids=md.topic_id.to_numpy(str)
 unique=np.unique(ids)
 rng=np.random.default_rng(20261202)
 by_topic={t:np.flatnonzero(ids==t) for t in unique}
 records=[]
 def stats(index,gates):
  eligible=qa[index]
  accept=eligible & np.isin(gates[index],['ESSOUFFLEMENT_PROBABLE','PERSISTANCE_PROBABLE'])
  take=index[accept]
  if len(take)==0:return 0,np.nan
  pred=(gates[take]=='PERSISTANCE_PROBABLE').astype(int)
  return float(accept.sum()/max(1,eligible.sum())),float(accuracy_score(y[take],pred))
 idx=np.arange(len(y))
 cover_new,acc_new=stats(idx,gates_new)
 cover_old,acc_old=stats(idx,gates_old)
 for _ in range(n_rep):
  sample=rng.choice(unique,size=len(unique),replace=True)
  ind=np.concatenate([by_topic[t] for t in sample])
  c_new,a_new=stats(ind,gates_new);c_old,a_old=stats(ind,gates_old)
  records.append([c_new-c_old,a_new-a_old])
 arr=np.asarray(records,dtype=float)
 return {'n_bootstrap':n_rep,'resampling_unit':'topic_id',
         'delta_coverage_new_minus_v2':float(cover_new-cover_old),
         'delta_coverage_ci95':np.nanpercentile(arr[:,0],[2.5,97.5]).tolist(),
         'delta_accepted_accuracy_new_minus_v2':float(acc_new-acc_old),
         'delta_accepted_accuracy_ci95':np.nanpercentile(arr[:,1],[2.5,97.5]).tolist(),
         'warning':'Descriptive, validation repeatedly used; not independent superiority proof.'}

def validate_previous(csv,md,y,qa):
 if not csv.is_file():return None,None
 old=pd.read_csv(csv,encoding='utf-8-sig',low_memory=False)
 keys=['topic_id','country_iso2','as_of_month']
 check(set(keys+['decision','label_real_observed_6m']).issubset(old),'Wrong V2 CSV schema')
 check(not old.duplicated(keys).any(),'Duplicate V2 validation rows')
 k=md[keys].copy();k['_position']=np.arange(len(k))
 j=k.merge(old[keys+['decision','label_real_observed_6m']],on=keys,how='left',validate='one_to_one')
 check(j.decision.notna().all() and len(j)==len(md),'V2 validation is incomplete')
 check(np.array_equal(j.label_real_observed_6m.to_numpy(int),y),'V2 labels differ: cannot compare')
 old_gate=j.decision.to_numpy(str)
 check(((old_gate=='ABSTENTION_QUALITE')==(~qa)).all(),'V2 QA mask differs')
 return old_gate,sha256(csv)

def eval_by_country(md,y,p,qa,gates):
 out=[]
 for c in sorted(md.country_iso2.unique()):
  ix=(md.country_iso2==c).to_numpy()
  d=metric_summary(y[ix],p[ix],qa[ix],gates[ix]);out.append({'country_iso2':c,**d})
 return out

def sensitivity_target(d,p,gates):
 """No re-fit: how fragile is the business proxy when ratio is changed?"""
 result=[]
 from sklearn.metrics import balanced_accuracy_score
 for ratio in (.70,.80,.90):
  thr=np.maximum(5,ratio*np.median(d['X'][:,0,-3:]*100,axis=1))
  sp=d['Y']>=thr[:,None]
  yt=(sp.sum(1)>=4)&(sp[:,-2:].any(1))
  q=d['qa'];a=q&np.isin(gates,['PERSISTANCE_PROBABLE','ESSOUFFLEMENT_PROBABLE'])
  pr=(gates[a]=='PERSISTANCE_PROBABLE').astype(int)
  result.append({'ratio':ratio,'n_quality_eligible':int(q.sum()),'positive_prevalence_eligible':float(yt[q].mean()),
                 'accuracy_accepted_same_model':float(accuracy_score(yt[a],pr)),
                 'balanced_accuracy_accepted_same_model':float(balanced_accuracy_score(yt[a],pr)) if len(set(yt[a]))==2 else None})
 return result

def run(args):
 os.environ['PYTHONHASHSEED']='42'
 d,manifest,hashes=v2.load_phase1(args.phase1)
 tr=d['train'];va=d['validation']
 check(not args.out.exists(),f'OUTPUT EXISTS; refusal to overwrite: {args.out}')
 check(not manifest['test_labels_exported'] and not manifest['test_predictions_computed'],'TEST was opened; STOP')
 a=asof_features(tr['X'],tr['md']);b=asof_features(va['X'],va['md']);cols=list(a.columns)
 qtr=tr['qa'];qva=va['qa'];A=a.loc[qtr].reset_index(drop=True);yt=tr['labels'][qtr];groups=tr['md'].topic_id.to_numpy()[qtr]
 check(len(set(groups))>=60 and len(np.unique(yt))==2,'Insufficient real train')
 vy=va['labels']; md=va['md'].reset_index(drop=True)
 candidates=[]; oofs={}; fold_seeds={}
 for name in CANDIDATES:
  selected_cols=choose_columns(name,cols)
  byseed=[]
  for seed in CV_SEEDS:
   p=oof_fit(A,yt,groups,selected_cols,name,seed)
   res={'name':name,'seed':seed,'auc':auc(yt,p),'brier':float(brier_score_loss(yt,p)),'n':len(yt)}
   byseed.append(res)
   if seed==CV_SEEDS[0]:oofs[name]=p
  candidate={'name':name,'features':len(selected_cols),'mean_auc':float(np.mean([z['auc'] for z in byseed])),
             'mean_brier':float(np.mean([z['brier'] for z in byseed])),
             'min_auc':float(np.min([z['auc'] for z in byseed])),'runs':byseed}
  # Prioritize discrimination, penalty for poorly behaved probability scores.
  candidate['selection_objective']=candidate['mean_auc']-0.25*candidate['mean_brier']
  candidates.append(candidate)
  print('CV',name,'AUC',round(candidate['mean_auc'],4),'Brier',round(candidate['mean_brier'],4),flush=True)
 candidates.sort(key=lambda z:z['selection_objective'],reverse=True)
 selected=candidates[0]['name'];scols=choose_columns(selected,cols)
 threshold,threshold_status=select_thresholds(yt,oofs[selected])
 model=make_model(selected);model.fit(A[scols],yt)
 pv=model.predict_proba(b[scols])[:,1]
 pg=gate(pv,qva,threshold)
 result=metric_summary(vy,pv,qva,pg)
 old_gate,old_hash=validate_previous(args.previous_v2,md,vy,qva)
 old_result=None;compare=None
 if old_gate is not None:
  accepted=np.isin(old_gate,['ESSOUFFLEMENT_PROBABLE','PERSISTANCE_PROBABLE'])
  pp=np.where(old_gate=='PERSISTANCE_PROBABLE',1,np.where(old_gate=='ESSOUFFLEMENT_PROBABLE',0,np.nan))
  old_result={'n_accepted':int(accepted.sum()),'coverage_of_quality_eligible':float(accepted.sum()/qva.sum()),
              'accepted_accuracy':float(accuracy_score(vy[accepted],pp[accepted])),
              'accepted_balanced_accuracy':float(balanced_accuracy_score(vy[accepted],pp[accepted]))}
  compare=bootstrap_delta(md,vy,qva,pg,old_gate)
 result['validation_by_country']=eval_by_country(md,vy,pv,qva,pg)
 summary={'status':'V3_REAL_TRAIN94_GROUP_CV_VALIDATION30_DIAGNOSTIC_TEST_UNOPENED',
   'method':'TRAIN-only repeated topic-stratified 4-fold CV; no synthetic, no TEST',
   'created_utc':datetime.now(timezone.utc).isoformat(),
   'source_gt_sha256':SHA_GT,'phase1_input_sha256':hashes,
   'train_topics_total':94,'train_topics_quality_eligible':int(len(set(groups))),
   'train_eligible_windows':int(qtr.sum()),'train_positive_prevalence':float(yt.mean()),
   'validation_topics_total':30,'validation_quality_eligible_windows':int(qva.sum()),
   'best_candidate_train_oof':selected,'candidate_selection':'max mean_auc - 0.25*mean_brier on TRAIN grouped CV ONLY',
   'candidate_cv':candidates,'gate_thresholds_train_only':threshold,'gate_threshold_selection_status':threshold_status,
   'validation_development_NOT_independent':True,
   'validation_metrics':result,'prior_v2_diagnostic':old_result,
   'bootstrap_differences_descriptive':compare,
   'threshold_sensitivity_NO_REFIT':sensitivity_target(va,pv,pg),
   'M1_M2_used_as_predictors':False,'m2_model_changed':False,'test_opened':False,
   'warning':['GT150 indices retrospectively normalized; real prospective backtest remains unverified.',
     'Six-month maintenance is a measurable index proxy, NOT real commercial trend durability.',
     'TRAIN OOF used to select model/threshold; OOF quality estimates optimistic.',
     'VALIDATION_30 was viewed in V1/V2 and here; differences NOT an independent proof.',
     'Scores are NOT certified probabilities. Predictions concern search interest, NOT sales.',
     'TEST23 reserved until final configuration freeze and independent protocol.']}
 args.out.mkdir(parents=True,exist_ok=False)
 artifact={'model':model,'features':scols,'name':selected,'threshold':threshold,
           'schema':'sillage_m3_v3_real_persistence_groupcv_v1','gt_sha256':SHA_GT,
           'sklearn_version':__import__('sklearn').__version__,
           'train_topics_quality_eligible':len(set(groups)),
           'validation_not_independent':True}
 joblib.dump(artifact,args.out/'modele_v3.joblib',compress=3)
 summary['model_sha256']=sha256(args.out/'modele_v3.joblib')
 if old_hash:summary['v2_validation_csv_sha256']=old_hash
 pred=md[['topic_id','country_iso2','as_of_month','target_month','target_value']].copy()
 pred['quality_eligible']=qva
 pred['true_persistence_observed_6m_PROXY']=vy
 pred['score_v3_uncalibrated']=pv
 pred['decision_v3']=pg
 if old_gate is not None:pred['decision_v2']=old_gate
 pred.to_csv(args.out/'predictions_validation_v3.csv',index=False,encoding='utf-8-sig')
 pd.DataFrame([{k:v for k,v in m.items() if k!='runs'} for m in candidates]).to_csv(args.out/'selection_cv_train.csv',index=False)
 pd.DataFrame(result['validation_by_country']).to_json(args.out/'metriques_par_pays_validation.json',orient='records',indent=2,force_ascii=False)
 (args.out/'rapport_v3.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
 print('\n=== V3 RESULTATS ===')
 print(json.dumps({k:summary[k] for k in ['status','best_candidate_train_oof','gate_thresholds_train_only','validation_metrics','prior_v2_diagnostic','bootstrap_differences_descriptive','model_sha256']},ensure_ascii=False,indent=2),flush=True)

if __name__=='__main__':
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--phase1',type=Path,default=DEFAULT_PHASE1)
 ap.add_argument('--previous-v2',type=Path,default=DEFAULT_PREVIOUS)
 ap.add_argument('--out',type=Path,required=True)
 run(ap.parse_args())
