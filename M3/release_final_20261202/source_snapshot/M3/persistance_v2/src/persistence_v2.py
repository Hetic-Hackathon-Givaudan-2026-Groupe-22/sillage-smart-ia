#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SILLAGE M3 V2: 6-month persistence forecast on REAL GT150, never synthetic.

Training and validation only: TRAIN 94 topics, VAL 30 topics; TEST 23 topics
is NEVER read by this file. M2 V4.3 remains frozen, not used as a model feature.

Business target is an OPERATIONAL proxy, not a verified durable-food-trend label:
relative interest at least 80% of last-three-month median (floor 5 points),
maintained in >=4 of the next 6 months and >=1 of the last 2 months.
Quality gate requires 6-month median>=5 and >=4 observed months >=3 in last 12.
"""
from __future__ import annotations
import argparse, copy, hashlib, json, random
import joblib
from pathlib import Path
from datetime import datetime, timezone
import numpy as np
import pandas as pd
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (balanced_accuracy_score, confusion_matrix, precision_score,
                             recall_score, f1_score, accuracy_score, roc_auc_score)

HERE=Path(__file__).resolve().parents[1]
M3=HERE.parents[0]
EXPECTED_SOURCE='c52ad6010a4854543a217005af00c1e66829b7e5e776245da76e1fa97d751c13'
EXPECTED_M1M2=False
OUTPUT_MONTHS=6
QUALITY_MIN_MEDIAN6=5.0
QUALITY_ACTIVE_LAST12=4
MAINTAIN_RATIO=.80
MAINTAIN_FLOOR=5.0
CLASS_THRESH_LOW=.35
CLASS_THRESH_HIGH=.65

def digest(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
 return h.hexdigest()

def check(cond,msg):
 if not cond: raise ValueError(msg)

def quality_gate(X):
 X=np.asarray(X,dtype=np.float32)
 check(X.ndim==3 and X.shape[1:]==(1,24),'X attendu (N,1,24)')
 xx=X[:,0,:]*100
 return ((np.median(xx[:,-6:],axis=1)>=QUALITY_MIN_MEDIAN6)&
         ((xx[:,-12:]>=3).sum(axis=1)>=QUALITY_ACTIVE_LAST12))

def sustain_threshold(X):
 return np.maximum(MAINTAIN_FLOOR, MAINTAIN_RATIO*np.median(X[:,0,-3:]*100,axis=1))

def true_persistence(Y,X):
 """Derived solely from six OBSERVED future monthly index values (not generated)."""
 check(Y.shape==(len(X),6),'six future actual months required')
 th=sustain_threshold(X)
 support=Y >= th[:,None]
 label=(support.sum(axis=1)>=4)&(support[:,-2:].any(axis=1))
 return label.astype(np.int64),support.sum(axis=1),th

def future_duration(values, thresholds):
 """First two successive months below current-month reference; right-censored at 6."""
 vals=np.asarray(values)
 th=np.asarray(thresholds).reshape(-1,1)
 good=vals>=th
 duration=np.full(len(vals),6,dtype=np.int64)
 for i in range(len(vals)):
  for j in range(1,6):
   if not good[i,j-1] and not good[i,j]:
    duration[i]=j-1
    break
 return duration

def load_phase1(path:Path):
 mf=path/'manifest_phase1.json'
 check(mf.is_file(),f'Manifest de Phase1 manquant: {mf}')
 manifest=json.loads(mf.read_text(encoding='utf-8'))
 check(manifest['source_gt_sha256']==EXPECTED_SOURCE,'GT150 source hash mismatch')
 check(manifest['status']=='M3_PHASE1_BUILD_COMPLETE_TEST_UNOPENED','Phase1 status incompatible')
 check(not manifest['test_labels_exported'] and not manifest['test_predictions_computed'], 'TEST ouvert: STOP')
 check(not manifest['model_m2_used'] and not manifest['m1_event_features_used_in_training'], 'M1/M2 must not be historical model inputs')
 check(manifest['window_months']==24 and manifest['horizons_months']==[1,3,6], 'Unsupported window/horizons')
 check(manifest['datasets']['train']['n_topics']==94 and manifest['datasets']['validation']['n_topics']==30, 'Invalid split sizes')
 out={}; hashes={'phase1_manifest':digest(mf)}
 for split in ['train','validation']:
  npz=path/f'{split}_w24.npz'; csv=path/f'{split}_metadata.csv'
  check(npz.is_file() and csv.is_file(),f'Missing {split} input')
  with np.load(npz,allow_pickle=False) as z: X=z['X'];y=z['y'];h=z['horizons']
  md=pd.read_csv(csv,low_memory=False,encoding='utf-8-sig')
  check(len(X)==len(y)==len(h)==len(md),'Incorrect length alignment')
  check(X.shape[1:]==(1,24),'Wrong 24-month window')
  check((h==md.horizon_months.to_numpy()).all(),'Metadata horizon order wrong')
  check(np.allclose(y*100,md.target_value.to_numpy(float),atol=1e-4),'Metadata target alignment wrong')
  check(not md.duplicated(['topic_id','country_iso2','as_of_month','horizon_months']).any(),'Duplicate samples')
  check(not md.isna().any().any(),'Missing input metadata')
  check(np.isfinite(X).all() and (X>=0).all() and (X<=1).all(),'Invalid values')
  check(set(h.tolist())=={1,3,6},'Missing horizon')
  check(md.topic_id.nunique()==(94 if split=='train' else 30),'Wrong topic counts')
  check((md.split==split).all(),'Bad split')
  check((md.target_month <= ('2024-10' if split=='train' else '2025-10')).all(),'Future target leakage')
  if split=='validation':check((md.as_of_month>='2024-11').all(),'Validation asof not scoped')
  # Horizon-6 examples are exactly those with all targets t+1 ... t+6 in split.
  loc=np.flatnonzero(h==6)
  base=md.iloc[loc].copy().reset_index(drop=True)
  xx=X[loc].copy()
  # Annual-sequence reconstruction uses only horizon-1 observed targets, not TEST.
  h1=md.loc[md.horizon_months.eq(1),['topic_id','country_iso2','target_month','target_value']].copy()
  check(not h1.duplicated(['topic_id','country_iso2','target_month']).any(),'Duplicate month targets')
  lookup=h1.set_index(['topic_id','country_iso2','target_month']).target_value
  next6=[]
  for j in range(1,7):
   dates=(pd.PeriodIndex(base.as_of_month,freq='M')+j).astype(str)
   keys=pd.MultiIndex.from_arrays([base.topic_id,base.country_iso2,dates])
   v=lookup.reindex(keys).to_numpy(float)
   check(np.isfinite(v).all(),f'Missing real future target at +{j}, split={split}')
   next6.append(v)
  Y=np.stack(next6,axis=1).astype('float32')
  check(np.allclose(Y[:,-1],base.target_value.to_numpy(float),atol=1e-4),'M+6 target mismatch')
  check(np.all((Y>=0)&(Y<=100)),'Invalid future values')
  q=quality_gate(xx)
  labels,support,th=true_persistence(Y,xx)
  duration=future_duration(Y,th)
  check(all(md.groupby('topic_id').country_iso2.nunique()>=1),'Bad topics')
  out[split]=dict(X=xx,Y=Y,md=base,qa=q,labels=labels,support=support,threshold=th,duration=duration)
  hashes[f'{split}_npz']=digest(npz);hashes[f'{split}_meta']=digest(csv)
 check(not (set(out['train']['md'].topic_id)&set(out['validation']['md'].topic_id)),'Concept leakage')
 return out,manifest,hashes

def hand_features(X):
 x=np.asarray(X,dtype=np.float32)[:,0,:]
 ma3=x[:,-3:].mean(1); ma6=x[:,-6:].mean(1);ma12=x[:,-12:].mean(1)
 peak12=x[:,-12:].max(1); zeros12=(x[:,-12:]<.01).mean(1)
 seasonal=x[:,-12:-6].mean(1)
 recent_delta=ma3-x[:,-6:-3].mean(1)
 slope=x[:,-1]-x[:,-6]
 volatility=x[:,-12:].std(1)
 return np.stack([ma3,ma6,ma12,peak12,zeros12,seasonal,recent_delta,slope,volatility],axis=1)

def majority_baseline(train,valid):
 mask=train['qa']; y=train['labels'][mask]
 majority=int(y.mean()>=.5)
 return np.full(int(valid['qa'].sum()),majority,dtype=int)

class PersistenceCNN(nn.Module):
 def __init__(self,width=16,dropout=.15):
  super().__init__()
  self.width=width;self.dropout_rate=float(dropout)
  self.encoder=nn.Sequential(
   nn.Conv1d(1,width,5,padding=2),nn.ReLU(),
   nn.Conv1d(width,width*2,3,padding=1),nn.ReLU(),
   nn.AdaptiveAvgPool1d(6),nn.Flatten())
  dim=width*2*6+6
  self.shared=nn.Sequential(nn.Linear(dim,48),nn.ReLU(),nn.Dropout(dropout))
  self.reg=nn.Linear(48,6)
  self.cls=nn.Linear(48,1)
  nn.init.zeros_(self.reg.weight);nn.init.zeros_(self.reg.bias)
 def forward(self,X):
  conv=self.encoder(X)
  last=X[:,0,-1];ma3=X[:,0,-3:].mean(1);ma6=X[:,0,-6:].mean(1)
  ma12=X[:,0,-12:].mean(1); std=X[:,0,-12:].std(1,unbiased=False)
  delta=ma3-X[:,0,-6:-3].mean(1)
  ctx=torch.stack([last,ma3,ma6,ma12,std,delta],dim=1)
  mix=self.shared(torch.cat([conv,ctx],dim=1))
  baseline=ma3[:,None].expand(-1,6)
  futures=baseline+.45*torch.tanh(self.reg(mix))
  return futures,self.cls(mix).squeeze(1)

def infer(model,X):
 model.eval(); p=[]; z=[]
 with torch.inference_mode():
  for i in range(0,len(X),2048):
   future,logits=model(torch.from_numpy(X[i:i+2048]).float())
   p.append(future.clamp(0,1).numpy()*100)
   z.append(logits.sigmoid().numpy())
 return np.concatenate(p),np.concatenate(z)

def scores(y,prob,threshold=.5):
 yy=np.asarray(y,dtype=int);pp=np.asarray(prob,dtype=float); cl=(pp>=threshold).astype(int)
 check(len(yy)==len(pp),'Metric array length mismatch')
 return {'n':int(len(yy)),'positives':int(yy.sum()),'positive_prevalence':round(float(yy.mean()),6),
  'accuracy':float(accuracy_score(yy,cl)),
  'balanced_accuracy':float(balanced_accuracy_score(yy,cl)),
  'precision_persistence':float(precision_score(yy,cl,zero_division=0)),
  'recall_persistence':float(recall_score(yy,cl,zero_division=0)),
  'F1_persistence':float(f1_score(yy,cl,zero_division=0)),
  'Brier_uncalibrated':float(np.mean((pp-yy)**2)),
  'roc_auc':float(roc_auc_score(yy,pp)) if len(set(yy))==2 else None,
  'confusion_matrix_truth_rows_0_1':confusion_matrix(yy,cl,labels=[0,1]).tolist()}

def export_linear_parameters(scaler,lr):
 return {'schema_version':'sillage_logistic_persistence_real_gt150_v1',
         'ordered_features':['ma3','ma6','ma12','peak12','zeros12','seasonal_prev6','recent_delta','slope','volatility'],
         'mean':scaler.mean_.astype(float).tolist(),
         'scale':scaler.scale_.astype(float).tolist(),
         'coef':lr.coef_[0].astype(float).tolist(),
         'intercept':float(lr.intercept_[0]),
         'classes':lr.classes_.astype(int).tolist(),
         'training_source':'TRAIN_94_REAL_GT150_ONLY',
         'interpretation':'Uncalibrated classifier score, not a probability of persistence in the real world'}

def infer_linear_json(X,params):
 v=hand_features(X)
 check(params['classes']==[0,1] and len(params['coef'])==9,'Invalid classifier schema')
 sc=np.array(params['scale'],dtype=float);check(np.all(sc>0),'Invalid scaler scale')
 zz=((v-np.array(params['mean'],dtype=float))/sc)@np.array(params['coef'],dtype=float)+float(params['intercept'])
 zz=np.clip(zz,-30,30)
 return 1/(1+np.exp(-zz))

def select_gates(prob,quality):
 p=np.asarray(prob,float);q=np.asarray(quality,bool)
 return np.where(~q,'ABSTENTION_QUALITE',np.where(p>=CLASS_THRESH_HIGH,'PERSISTANCE_PROBABLE',
            np.where(p<=CLASS_THRESH_LOW,'ESSOUFFLEMENT_PROBABLE','REVUE_INCERTITUDE')))

def consensus_gate(cnn_score,lr_score,quality):
 """Conservative, non-calibrated consensus. Requires agreement of TWO trained models.

 A label is not emitted when the models disagree; thresholds were frozen for
 this candidate after DEVELOPMENT validation, not on independent TEST.
 """
 c=np.asarray(cnn_score,float);l=np.asarray(lr_score,float);q=np.asarray(quality,bool)
 return np.where(~q,'ABSTENTION_QUALITE',np.where((c>=CLASS_THRESH_HIGH)&(l>=CLASS_THRESH_HIGH),
              'PERSISTANCE_PROBABLE',np.where((c<=CLASS_THRESH_LOW)&(l<=CLASS_THRESH_LOW),
              'ESSOUFFLEMENT_PROBABLE','REVUE_INCERTITUDE')))

def persistence_metrics(md,Y,X,quality,y_true,pred,p,majority,lr_pred_all):
 vis=quality;v=md.loc[vis].copy();t=y_true[vis];future=pred[vis]
 check(int(vis.sum())>0,'No eligible validation')
 model=scores(t,p[vis]);baseline=scores(t,majority.astype(float))
 ensemble_prob=(p+lr_pred_all)/2
 ensemble_scores=scores(t,ensemble_prob[vis])
 threshold=sustain_threshold(X)
 pred_lab,_support,_=true_persistence(pred,X)
 model['trajectory_rule_accuracy']=float(accuracy_score(t,pred_lab[vis]))
 model['trajectory_rule_balanced_accuracy']=float(balanced_accuracy_score(t,pred_lab[vis]))
 model['MAE_six_months_all_validation']=float(np.abs(pred-Y).mean())
 model['MAE_six_months_quality_eligible']=float(np.abs(pred[vis]-Y[vis]).mean())
 base_numeric=np.broadcast_to(np.mean(X[:,0,-3:],axis=1)[:,None]*100,Y.shape)
 model['MAE_six_months_ma3_baseline']=float(np.abs(base_numeric-Y).mean())
 gates=consensus_gate(p,lr_pred_all,quality)
 reviewed=np.isin(gates,['REVUE_INCERTITUDE'])
 accepted=np.isin(gates,['PERSISTANCE_PROBABLE','ESSOUFFLEMENT_PROBABLE'])
 operational={'n_all':int(len(gates)),'n_qa_abstention':int((~quality).sum()),
   'n_qa_eligible':int(vis.sum()),'n_accepted':int(accepted.sum()),
   'n_review_uncertainty':int(reviewed.sum()),
   'gate_policy':'CNN_and_logistic_concordance_at_fixed_0.35_0.65; quality-first',
   'n_probable_persistence':int((gates=='PERSISTANCE_PROBABLE').sum()),
   'n_probable_essoufflement':int((gates=='ESSOUFFLEMENT_PROBABLE').sum()),
   'coverage_on_qa_eligible':float(accepted.sum()/vis.sum()),
   'accepted_accuracy':float(accuracy_score(y_true[accepted],(ensemble_prob[accepted]>=.5).astype(int))) if accepted.sum() else None,
   'accepted_balanced_accuracy':float(balanced_accuracy_score(y_true[accepted],(ensemble_prob[accepted]>=.5).astype(int))) if accepted.sum() and len(set(y_true[accepted]))==2 else None}
 bycountry=[]
 for c in sorted(md.country_iso2.unique()):
  ids=vis & md.country_iso2.eq(c).to_numpy()
  if ids.sum()==0:continue
  s=scores(y_true[ids],p[ids]);bycountry.append({'country_iso2':c,'n':int(ids.sum()),'positive_prevalence':s['positive_prevalence'],'balanced_accuracy':s['balanced_accuracy'],'F1_persistence':s['F1_persistence'],'MAE_6m':float(np.abs(pred[ids]-Y[ids]).mean())})
 return {'cnn':model,'majority_baseline':baseline,'consensus_score':ensemble_scores,
         'operational_gates':operational,'logistic_baseline':scores(t,lr_pred_all[vis])},bycountry,gates

def fit_one(train,val,config,seed,epochs=20,patience=5):
 random.seed(seed);np.random.seed(seed);torch.manual_seed(seed);torch.set_num_threads(min(4,torch.get_num_threads()))
 model=PersistenceCNN(config['width'],config['dropout'])
 x=torch.from_numpy(train['X']).float();yy=torch.from_numpy(train['Y']/100).float()
 lab=torch.from_numpy(train['labels']).float();q=torch.from_numpy(train['qa'].astype('float32'))
 obs=train['labels'][train['qa']]; posw=float((obs==0).sum()/max(1,(obs==1).sum()))
 posweight=torch.tensor([posw],dtype=torch.float32)
 opt=torch.optim.AdamW(model.parameters(),lr=config['lr'],weight_decay=.0001)
 dl=DataLoader(TensorDataset(x,yy,lab,q),batch_size=512,shuffle=True,num_workers=0)
 best=None; best_ep=0; best_metric=-1e9;history=[]
 for ep in range(1,epochs+1):
  model.train(); losses=[]
  for bx,by,bl,bq in dl:
   opt.zero_grad();f,logit=model(bx)
   num=nn.functional.smooth_l1_loss(f,by,beta=.1)
   per=nn.functional.binary_cross_entropy_with_logits(logit,bl,pos_weight=posweight,reduction='none')
   classification=(per*bq).sum()/bq.sum().clamp_min(1)
   loss=num+.065*classification
   loss.backward();nn.utils.clip_grad_norm_(model.parameters(),max_norm=1)
   opt.step(); losses.append(float(loss.item()))
  ff,pp=infer(model,val['X']); qa=val['qa'];m=scores(val['labels'][qa],pp[qa]);mae=float(np.abs(ff-val['Y']).mean())
  # composite selection declared before test, on VALIDATION; not independent.
  metric=float(m['balanced_accuracy']-.004*mae)
  history.append({'epoch':ep,'train_loss':float(np.mean(losses)),'val_balacc':m['balanced_accuracy'],
                  'val_F1':m['F1_persistence'],'val_MAE6':mae,'selection_metric':metric})
  if metric>best_metric+1e-6:
   best_metric=metric;best_ep=ep;best=copy.deepcopy(model.state_dict())
  if ep-best_ep>=patience:break
 model.load_state_dict(best)
 return model,best_ep,pd.DataFrame(history),best_metric

def train_main(args):
 phase1=Path(args.phase1);data,manifest,hashes=load_phase1(phase1)
 dest=Path(args.out)
 check(not dest.exists(),f'OUTPUT EXISTS; no overwrite: {dest}')
 train=data['train'];valid=data['validation']
 print('GT150 REEL : train',len(train['X']),'validation',len(valid['X']),'eligible train/val',int(train['qa'].sum()),int(valid['qa'].sum()),flush=True)
 # LR baseline ONLY TRAIN REAL; evaluator does not use it as target/feature for CNN.
 scaler=StandardScaler().fit(hand_features(train['X'])[train['qa']])
 lr=LogisticRegression(C=1.,max_iter=1000,class_weight='balanced',random_state=42)
 lr.fit(scaler.transform(hand_features(train['X'])[train['qa']]),train['labels'][train['qa']])
 pp_lr=lr.predict_proba(scaler.transform(hand_features(valid['X'])[valid['qa']]))[:,1]
 lr_prob_all=lr.predict_proba(scaler.transform(hand_features(valid['X'])))[:,1]
 logis_metrics=scores(valid['labels'][valid['qa']],pp_lr)
 majority=majority_baseline(train,valid)
 baseline_scores=scores(valid['labels'][valid['qa']],majority.astype(float))
 candidates=[{'width':12,'dropout':.10,'lr':.001},{'width':16,'dropout':.20,'lr':.001},
             {'width':16,'dropout':.20,'lr':.0003}]
 fitted=[]
 for n,config in enumerate(candidates,1):
  print('TRAIN CANDIDAT',n,config,flush=True)
  model,bep,hist,metric=fit_one(train,valid,config,seed=42,epochs=args.epochs,patience=args.patience)
  yp,prob=infer(model,valid['X']);metr=scores(valid['labels'][valid['qa']],prob[valid['qa']]);
  fitted.append((metric,n,config,model,bep,hist,yp,prob,metr))
  print('  best epoch',bep,'BalancedAcc',round(metr['balanced_accuracy'],4),'F1',round(metr['F1_persistence'],4),'MAE6',round(float(np.abs(yp-valid['Y']).mean()),3),flush=True)
 best=max(fitted,key=lambda z:(z[0],-z[1]))
 _,num,config,model,bep,hist,yp,prob,metr=best
 metrics,bycountry,gates=persistence_metrics(valid['md'],valid['Y'],valid['X'],valid['qa'],valid['labels'],yp,prob,majority,lr_prob_all)
 valout=valid['md'][['topic_id','country_iso2','as_of_month']].copy()
 valout['quality_status']=np.where(valid['qa'],'ANALYSABLE','ABSTENTION_QUALITE')
 valout['maintain_threshold_index_points']=valid['threshold']
 valout['label_real_observed_6m']=valid['labels'];valout['observed_support_months_6m']=valid['support']
 valout['observed_duration_censored_at_6m']=valid['duration']
 valout['persistence_score_cnn_uncalibrated']=prob
 valout['persistence_score_logistic_uncalibrated']=lr_prob_all
 valout['persistence_consensus_score_uncalibrated']=(prob+lr_prob_all)/2
 valout['decision']=gates
 valout['estimated_duration_0_6m']=future_duration(yp,valid['threshold'])
 valout['numeric_trajectory_consistency']=true_persistence(yp,valid['X'])[0]
 for j in range(1,7):
  valout[f'observed_M{j}']=valid['Y'][:,j-1]
  valout[f'predicted_M{j}']=yp[:,j-1]
 dest.mkdir(parents=True,exist_ok=False)
 for _,n,c,mm,ep,history,_,_,mets in fitted:
  (dest/f'candidate_{n}').mkdir()
  history.to_csv(dest/f'candidate_{n}'/'history.csv',index=False)
  with (dest/f'candidate_{n}'/'config.json').open('w',encoding='utf8') as f:
   json.dump({'config':c,'best_epoch':ep,'validation_metrics':mets},f,indent=2,ensure_ascii=False)
 torch.save(model.state_dict(),dest/'modele_persistence_6m_cnn_v2_state_dict.pt')
 joblib.dump({'scaler':scaler,'classifier':lr,'input_features':9,'fitted_only_on_train':True},
             dest/'baseline_persistence_logistic_real_train.joblib')
 (dest/'baseline_persistence_logistic_portable.json').write_text(
    json.dumps(export_linear_parameters(scaler,lr),ensure_ascii=False,indent=2),encoding='utf-8')
 valout.to_csv(dest/'validation_predictions_real.csv',index=False)
 pd.DataFrame(bycountry).to_csv(dest/'validation_by_country.csv',index=False)
 m={'status':'M3_PERSISTENCE_V2_REAL_GT150_VALIDATION_COMPLETE_TEST_UNOPENED',
    'source_gt_sha256':EXPECTED_SOURCE,
    'trained_on_real_data_only':True,'synthetic_examples':0,'train_topics':94,'validation_topics':30,
    'train_windows_all_six_future_months':int(len(train['X'])),
    'validation_windows_all_six_future_months':int(len(valid['X'])),
    'n_train_quality_eligible':int(train['qa'].sum()),'n_val_quality_eligible':int(valid['qa'].sum()),
    'test_opened':False,'m1_m2_as_training_features':False,
    'model_m2_untouched':True,'target_policy':{
      'maintenance_ratio_of_median_last_3m':MAINTAIN_RATIO,'minimum_reference_index':MAINTAIN_FLOOR,
      'six_month_condition':'maintained >=4 of 6 and >=1 of final 2',
      'eligibility':'median last 6m >=5 and >=4 months with index >=3 over last12',
      'labels_source':'NEXT SIX MONTHLY ACTUAL REAL GT150 OBSERVATIONS',
      'proxy_not':'Not a certified business label or a claim that food trends last exactly six months'},
    'decision_thresholds_fixed_before_validation':{'probably_fades_lte':CLASS_THRESH_LOW,'probably_persists_gte':CLASS_THRESH_HIGH},
    'chosen_candidate_index':num,'chosen_hyperparams':config,'best_epoch_selected_on_validation':bep,
    'validation_development_NOT_independent':True,
    'selected_model_weights_sha256':digest(dest/'modele_persistence_6m_cnn_v2_state_dict.pt'),
    'logistic_baseline_sha256':digest(dest/'baseline_persistence_logistic_real_train.joblib'),
    'logistic_baseline_portable_json_sha256':digest(dest/'baseline_persistence_logistic_portable.json'),
    'operational_decision_policy':'Conservative CNN+logistic agreement; quality gate; no calibrated probability',
    'phase1_input_sha256':hashes,
    'metrics_on_validation':metrics,
    'persistence_binary_note':'score is not calibrated probability; no certainty/probabilities in final LLM text',
    'duration_note':'Right-censored at 6 months; cannot infer beyond horizon',
    'limits':[
      'GT indices retrospectively normalized to full export period; prospectivity is approximate.',
      'CNN candidate and epoch and final consensus policy reviewed using validation; no independent performance claims.',
      'Concept-level disjoint: TRAIN94, VAL30; TEST23 never accessed.',
      'The statistical persistence proxy is not business-validated trend durability.',
      'No causal attribution, no sales inference, no proof of concept emergence from M1.',
      'M2 V4.3 frozen and not a numerical input to CNN V2.',
      'Do not claim production certification or pricing without licensing/privacy/security/independent testing.'],
    'created_utc':datetime.now(timezone.utc).isoformat()}
 (dest/'rapport_validation_real.json').write_text(json.dumps(m,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf8')
 print('\nRESULT',json.dumps({'status':m['status'],'best_config':config,'metrics':metrics,'checkpoint':str(dest/'modele_persistence_6m_cnn_v2_state_dict.pt')},indent=2,ensure_ascii=False),flush=True)

if __name__=='__main__':
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--phase1',type=Path,default=M3/'runs'/'phase1_gt150_w24_001')
 ap.add_argument('--out',type=Path,default=M3/'runs'/'persistence_v2_real_001')
 ap.add_argument('--epochs',type=int,default=20)
 ap.add_argument('--patience',type=int,default=5)
 args=ap.parse_args()
 check(3<=args.epochs<=80 and 2<=args.patience<=20,'Bad epochs/patience')
 train_main(args)
