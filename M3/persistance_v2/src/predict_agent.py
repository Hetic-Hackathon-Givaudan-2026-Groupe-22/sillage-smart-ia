#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M3 V2 -> factual, citation-ready JSON for the first SILLAGE RAG agent.

Uses only *already trained*, hash-verified CNN V1, CNN V2 and LR V2.
The already frozen M2 CSV is a gate, NOT a numerical training feature.
Never reads target labels, or TEST data, or uses synthetic examples.
"""
from __future__ import annotations
import argparse, csv, json, hashlib, sys
from pathlib import Path
from datetime import datetime, timezone
import numpy as np
import pandas as pd
import torch

HERE=Path(__file__).resolve().parents[1]
M3=HERE.parents[0]
ROOT=M3.parent
sys.path.insert(0,str(HERE/'src'))
import persistence_v2 as v2

V1_MODEL_SHA='bd9a366d7c7d7019b5d0ee25ba5e7071c0cddb649badc20684b9efd03e4bcf62'
M2_FROZEN_SHA='5332338396a67789fabc31125d547060b19f403976eb40aae96f277f85653f04'
DEFAULT_GT=ROOT/'M2/data/collecte_gt150/GT150_TECH_20261201T115640Z/csv/02_M3_M4_SERIES_94MOIS_TECH_PASS.csv'
DEFAULT_M1=M3/'integration_m1_m2_eval/runs/integration_courante_001/concepts_m1_selectionnes.csv'
DEFAULT_M2=M3/'integration_m1_m2_eval/runs/integration_courante_001/predictions_m2_courantes.csv'
DEFAULT_V1=M3/'runs/cnn_w24_v1/cnn1d_multihorizon_w24_state_dict.pt'
PRETRAINED=HERE/'pretrained'


def load_trusted_models(weights_v2,lr_file,manifest_path,weights_v1):
 manifest=json.loads(Path(manifest_path).read_text(encoding='utf-8'))
 v2.check(manifest['test_opened'] is False,'TEST status incompatible')
 v2.check(manifest.get('source_gt_sha256')==v2.EXPECTED_SOURCE,'Wrong source version')
 v2.check(v2.digest(weights_v2)==manifest['selected_model_weights_sha256'],'V2 CNN integrity failure')
 v2.check(v2.digest(lr_file)==manifest['logistic_baseline_portable_json_sha256'],'Portable LR integrity failure')
 v2.check(v2.digest(weights_v1)==V1_MODEL_SHA,'CNN V1 integrity failure')
 config=manifest['chosen_hyperparams']
 model=v2.PersistenceCNN(config['width'],config['dropout'])
 model.load_state_dict(torch.load(weights_v2,map_location='cpu',weights_only=True))
 lr=json.loads(Path(lr_file).read_text(encoding='utf-8'))
 v2.check(lr['training_source']=='TRAIN_94_REAL_GT150_ONLY','LR training source incompatible')
 sys.path.insert(0,str(M3))
 from entrainer_cnn1d import CNN1DMultiHorizon
 v1=CNN1DMultiHorizon()
 v1.load_state_dict(torch.load(weights_v1,map_location='cpu',weights_only=True))
 model.eval();v1.eval()
 return model,lr,v1,manifest


def read_inputs(gtpath,m1path,m2path,asof):
 v2.check(v2.digest(gtpath)==v2.EXPECTED_SOURCE,'GT150 source hash mismatch')
 gt=pd.read_csv(gtpath,encoding='utf-8-sig',low_memory=False)
 m1=pd.read_csv(m1path,encoding='utf-8-sig',low_memory=False)
 m2=pd.read_csv(m2path,encoding='utf-8-sig',low_memory=False)
 for col in ['topic_id','country_iso2','period_start','value','normalization_scope_id','is_synthetic','data_status','source_url']:
  v2.check(col in gt.columns,'GT150 missing column '+col)
 v2.check({'topic_id','as_of'}<=set(m1.columns),'M1 selected-contract invalid')
 v2.check({'topic_id','classification','operational_gate','as_of_month'}<=set(m2.columns),'M2 frozen-predictions-contract invalid')
 v2.check(gt.is_synthetic.astype(str).str.lower().eq('false').all(),'Synthetic data forbidden')
 v2.check(gt.data_status.eq('TECHNICAL_PASS_NOT_BUSINESS_VALIDATED').all(),'GT150 quality status invalid')
 gt['period']=pd.to_datetime(gt.period_start,errors='raise')
 v2.check(gt.value.between(0,100).all(),'Invalid GT150 index values')
 v2.check(not gt.duplicated(['topic_id','country_iso2','period']).any(),'Duplicate GT150 source rows')
 v2.check(not m2.duplicated(['topic_id']).any(),'M2 must classify one global topic')
 m1=m1.loc[m1.as_of.str.slice(0,7).le(asof)].copy()
 v2.check(m1.topic_id.nunique()>0,'No M1 topic at this cutoff')
 # Filter to existing M1 concepts and <=as_of. No unlabeled TEST or future GT data ever enter features.
 gt=gt.loc[gt.topic_id.isin(set(m1.topic_id)) & (gt.period.dt.strftime('%Y-%m')<=asof)].copy()
 m2=m2.loc[m2.topic_id.isin(set(m1.topic_id))].copy()
 m1=m1.sort_values('as_of').drop_duplicates('topic_id',keep='last')
 return gt,m1,m2


def to_row_json(topic,country,source,series,X,asof,m1row,m2row,future_months,score_cnn,score_lr,v1pred):
 quality=bool(v2.quality_gate(X[None])[0])
 scoreavg=float((score_cnn+score_lr)/2)
 status=str(v2.consensus_gate(np.array([score_cnn]),np.array([score_lr]),np.array([quality]))[0])
 # M2 is global-across-countries; a non-validated M2 classification cannot make the final signal verified.
 m2status=str(m2row['operational_gate']) if m2row is not None else 'M2_ABSENT'
 if status not in ('ABSTENTION_QUALITE',) and m2status!='CLASSIFICATION_EXPLOITABLE_SOUS_RESERVE_VALIDATION_METIER':
  status='REVUE_M2_NON_VALIDEE'
 values=X[0,:]*100
 latest=float(values[-1]);recent3=float(np.median(values[-3:]));th=float(v2.sustain_threshold(X[None])[0])
 support,_,_=v2.true_persistence(future_months[None],X[None])
 estimated_duration=int(v2.future_duration(future_months[None],np.array([th]))[0])
 trajectory_support=bool(support[0])
 if status=='PERSISTANCE_PROBABLE':
  text='Maintien du signal de recherche sur six mois favorisé par deux modèles, sans garantie.'
 elif status=='ESSOUFFLEMENT_PROBABLE':
  text='Risque d’essoufflement du signal de recherche sur six mois, sans garantie.'
 elif status=='REVUE_M2_NON_VALIDEE':
  text='Conclusion automatique suspendue : classification M2 à revoir.'
 elif status=='ABSTENTION_QUALITE':
  text='Signal historique insuffisant : aucune conclusion fiable sur sa persistance.'
 else:
  text='Les modèles ne convergent pas suffisamment : revue humaine nécessaire.'
 evidence={'dataset':'GT150','metric':'relative_search_interest_index_0_100',
   'source_url':str(source['source_url']),'normalization_scope_id':str(source['normalization_scope_id']),
   'last_observed_month':asof,'last_observed_index':round(latest,2),'median_last_3m_index':round(recent3,2),
   'source_gt_sha256':v2.EXPECTED_SOURCE}
 out={
  'schema_version':'sillage_agent_m3_persistence_v2_20261202',
  'topic_id':topic,'country_iso2':country,'as_of_month':asof,
  'forecast_target':'relative_google_search_interest_not_sales',
  'decision_6_months':status,
  'decision_is_business_certified':False,
  'score_consensus_not_calibrated':round(scoreavg,4),
  'score_cnn_not_calibrated':round(float(score_cnn),4),
  'score_logistic_not_calibrated':round(float(score_lr),4),
  'threshold_reference_index':round(th,2),
  'predicted_duration_months_censored_at_6':estimated_duration,
  'predicted_six_month_rule_by_trajectory':trajectory_support,
  'forecasts_main_v1':{f'M_plus_{h}':{'month':str((pd.Period(asof,freq='M')+h)),
                                  'index':round(float(v1pred[i]),2)} for i,h in enumerate([1,3,6])},
  'trajectory_exploratory_v2':[{'horizon_months':i+1,'month':str((pd.Period(asof,freq='M')+(i+1))),
                                'index':round(float(future_months[i]),2)} for i in range(6)],
  'm1_context':{'last_detection_date':str(m1row['as_of']),
                'historical_detection_only':True},
  'm2_context':{'classification_global':str(m2row['classification']) if m2row is not None else None,
                'operational_gate':m2status,'m2_as_of_month':str(m2row['as_of_month']) if m2row is not None else None,
                'model_sha256':M2_FROZEN_SHA},
  'evidence':[evidence],
  'rag_factual_summary_fr':text,
  'rag_recommendation_policy':'Never claim business durability, causation, sales or citations beyond these exact observed datasets. No factual claim about news or products without retrieved evidence.',
  'restrictions':['Uncalibrated model scores, not confidence percentages',
    'GT150 normalization is retrospective',
    'Duration right-censored at 6 months',
    'V2 performance selected on development validation, not independent TEST',
    'M2 classifies the global concept, M3 forecast is market-specific',
    'No real labels of commercial market durability']}
 return out


def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--gt',type=Path,default=DEFAULT_GT)
 ap.add_argument('--m1',type=Path,default=DEFAULT_M1)
 ap.add_argument('--m2',type=Path,default=DEFAULT_M2)
 ap.add_argument('--v1-model',type=Path,default=DEFAULT_V1)
 ap.add_argument('--v2-model',type=Path,default=PRETRAINED/'modele_persistence_6m_cnn_v2_state_dict.pt')
 ap.add_argument('--lr-model',type=Path,default=PRETRAINED/'baseline_persistence_logistic_portable.json')
 ap.add_argument('--v2-manifest',type=Path,default=PRETRAINED/'rapport_validation_real.json')
 ap.add_argument('--as-of',default='2026-10')
 ap.add_argument('--out',type=Path,default=M3/'runs'/'agent_persistence_v2_oct2026_001')
 args=ap.parse_args()
 v2.check(not args.out.exists(),f'Output already exists: {args.out}')
 v2.check(pd.Period(args.as_of,freq='M')<=pd.Period('2026-10',freq='M'),'GT150 ends in 2026-10')
 for pp in [args.gt,args.m1,args.m2,args.v1_model,args.v2_model,args.lr_model,args.v2_manifest]:
  v2.check(pp.is_file(),f'Missing required file: {pp}')
 model,lr,v1,manifest=load_trusted_models(args.v2_model,args.lr_model,args.v2_manifest,args.v1_model)
 gt,m1,m2=read_inputs(args.gt,args.m1,args.m2,args.as_of)
 m2d=m2.set_index('topic_id').to_dict('index')
 m1d=m1.set_index('topic_id').to_dict('index')
 rows=[];skips=[]
 for (topic,country),g in gt.groupby(['topic_id','country_iso2'],sort=True):
  g=g.sort_values('period')
  if g.period.dt.strftime('%Y-%m').iloc[-1]!=args.as_of or len(g)<24:
   skips.append({'topic_id':topic,'country_iso2':country,'reason':'INSUFFICIENT_HISTORY_OR_NOT_CURRENT_ASOF'});continue
  if g.normalization_scope_id.nunique()!=1:
   skips.append({'topic_id':topic,'country_iso2':country,'reason':'MULTIPLE_NORM_SCOPES'});continue
  if pd.date_range(g.period.iloc[-24],g.period.iloc[-1],freq='MS').size!=24:
   skips.append({'topic_id':topic,'country_iso2':country,'reason':'IRREGULAR_HISTORY'});continue
  X=(g.value.to_numpy(dtype=np.float32)[-24:]/100.).reshape(1,1,24)
  futures,cnnscore=v2.infer(model,X)
  lrscore=v2.infer_linear_json(X,lr)
  inp=torch.from_numpy(X).float()
  with torch.inference_mode():
   h=torch.tensor([1,3,6]);v1p=v1(inp.repeat(3,1,1),h).clamp(0,1).numpy()*100
  m2row=m2d.get(topic)
  # Stale M2 features are not accepted as current evidence.
  if m2row is not None and str(m2row['as_of_month'])!=args.as_of:
   m2row=dict(m2row,operational_gate='M2_ASOF_MISMATCH')
  rows.append(to_row_json(topic,country,g.iloc[-1],g,X[0],args.as_of,m1d[topic],m2row,
                          futures[0],float(cnnscore[0]),float(lrscore[0]),v1p))
 v2.check(rows,'No GT150 series matched M1 signals and asof date')
 args.out.mkdir(parents=True,exist_ok=False)
 (args.out/'agent_payloads.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
 pd.DataFrame([{'topic_id':r['topic_id'],'country_iso2':r['country_iso2'],
                'as_of_month':r['as_of_month'],'decision_6_months':r['decision_6_months'],
                'duration_estimate_0_6m':r['predicted_duration_months_censored_at_6'],
                'm2_gate':r['m2_context']['operational_gate']} for r in rows]).to_csv(args.out/'agent_summary.csv',index=False)
 if skips: pd.DataFrame(skips).to_csv(args.out/'excluded_series.csv',index=False)
 info={'status':'AGENT_PAYLOADS_REAL_GT150_CREATED_NO_TRAINING','as_of_month':args.as_of,
       'n_market_forecasts':len(rows),'n_excluded_series':len(skips),
       'decisions':pd.Series([r['decision_6_months'] for r in rows]).value_counts().to_dict(),
       'sha':{'gt150':v2.digest(args.gt),'m1':v2.digest(args.m1),'m2_csv':v2.digest(args.m2),
              'cnn_v1':v2.digest(args.v1_model),'cnn_v2':v2.digest(args.v2_model),
              'logistic':v2.digest(args.lr_model)},
       'test_opened':False,'m2_model_refit':False,'cnn_refit':False,
       'created_utc':datetime.now(timezone.utc).isoformat()}
 (args.out/'run_manifest.json').write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps(info,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
