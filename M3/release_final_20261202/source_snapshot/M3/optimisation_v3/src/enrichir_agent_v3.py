#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Append V3 persistence decision to existing genuine V2 M1/M2/M3 agent payload.

Does not modify the source payload or change CNN V1/V2, M2 or M1. Requires
trusted local V3 joblib, real GT150 master CSV and existing V2 agent payloads.
Outputs are new JSON/CSV + manifest, with safe RAG wording. Not test metrics.
"""
from __future__ import annotations
import argparse, json, hashlib, sys
from pathlib import Path
from datetime import datetime, timezone
import numpy as np
import pandas as pd
import joblib
import sklearn

THIS=Path(__file__).resolve().parent
M3=THIS.parents[1]
sys.path.insert(0,str(THIS))
import optimiser_v3 as opt

GT=M3.parent/'M2'/'data'/'collecte_gt150'/'GT150_TECH_20261201T115640Z'/'csv'/'02_M3_M4_SERIES_94MOIS_TECH_PASS.csv'
PAYLOAD=M3/'runs'/'agent_persistence_v2_oct2026_001'/'agent_payloads.json'
V3_DIR=M3/'optimisation_v3'/'pretrained'/'real_train94_oof_v3'


def check_model(path,report):
 opt.check(path.is_file() and report.is_file(),'V3 model/report missing')
 r=json.loads(report.read_text(encoding='utf-8'))
 opt.check(r.get('test_opened') is False,'TEST must remain closed')
 opt.check(opt.sha256(path)==r['model_sha256'],'V3 model SHA256 mismatch')
 a=joblib.load(path) # TRUSTED local artefact ONLY after sha verification
 opt.check(a.get('schema')=='sillage_m3_v3_real_persistence_groupcv_v1','V3 schema mismatch')
 opt.check(a['gt_sha256']==opt.SHA_GT,'Wrong GT provenance')
 opt.check(a['sklearn_version']==sklearn.__version__,
           f'scikit-learn mismatch: model created with {a["sklearn_version"]}, current {sklearn.__version__}; re-train V3 locally')
 return a


def analyze_real(gt,concept,country,asof):
 x=gt.loc[(gt.topic_id==concept)&(gt.country_iso2==country)&(gt.month<=asof)].sort_values('month')
 if len(x)<24:return None,'HISTORIQUE_MOINS_24_MOIS'
 x=x.tail(24)
 desired=pd.period_range(end=asof,periods=24,freq='M').astype(str)
 if list(x.month)!=list(desired):return None,'HISTORIQUE_NON_CONTINU_OU_NON_ACTUEL'
 if x.normalization_scope_id.nunique()!=1:return None,'NORMALISATION_MULTIPLE'
 if x.value.isna().any() or not x.value.between(0,100).all():return None,'VALEURS_INVALIDES'
 return x,'OK'


def business_gate(status,old):
 m2=old.get('m2_context') or {}
 m2status=m2.get('operational_gate')
 if status=='ABSTENTION_QUALITE':
  return 'ABSTENTION_QUALITE','Signal insuffisant pour conclure à six mois.'
 if m2status!='CLASSIFICATION_EXPLOITABLE_SOUS_RESERVE_VALIDATION_METIER':
  return 'REVUE_M2_NON_VALIDEE','La décision M2 doit être revue avant toute conclusion métier.'
 if status=='PERSISTANCE_PROBABLE':
  return 'MAINTIEN_RELATIF_PROBABLE_6M','Le maintien relatif de l’intérêt de recherche sur six mois est favorisé par le modèle, sans garantie.'
 if status=='ESSOUFFLEMENT_PROBABLE':
  # Low precision for fading on historical development validation (~69%).
  return 'RISQUE_ESSOUFFLEMENT_A_VERIFIER','Risque d’essoufflement du signal de recherche : vérification humaine requise.'
 return 'REVUE_INCERTITUDE','Informations insuffisamment discriminantes : conclusion suspendue.'


def run(args):
 opt.check(not args.out.exists(),f'Output already exists: {args.out}')
 for pp in [args.gt,args.payloads,args.model,args.report]:opt.check(pp.is_file(),f'Missing input: {pp}')
 opt.check(opt.sha256(args.gt)==opt.SHA_GT,'GT150 source sha mismatch')
 artifact=check_model(args.model,args.report)
 gt=pd.read_csv(args.gt,encoding='utf-8-sig',low_memory=False)
 expected={'topic_id','country_iso2','period_start','value','normalization_scope_id','source','source_url','is_synthetic','data_status'}
 opt.check(expected.issubset(gt.columns),'GT150 schema incomplete')
 opt.check(not gt.is_synthetic.astype(str).str.lower().isin(['true','1','yes']).any(),'Synthetic GT rows forbidden')
 opt.check(gt.data_status.eq('TECHNICAL_PASS_NOT_BUSINESS_VALIDATED').all(),'GT row source status unexpected')
 gt['month']=pd.to_datetime(gt.period_start,errors='raise').dt.strftime('%Y-%m')
 opt.check(not gt.duplicated(['topic_id','country_iso2','month']).any(),'Duplicated GT observations')
 base=json.loads(args.payloads.read_text(encoding='utf-8'))
 opt.check(isinstance(base,list) and base,'V2 agent payload must be a non-empty list')
 keys=set();out=[];skips=[]
 for row in base:
  topic=str(row['topic_id']);country=str(row['country_iso2']);asof=str(row['as_of_month'])
  key=(topic,country,asof)
  opt.check(key not in keys,'Duplicate agent source row')
  keys.add(key)
  opt.check(asof<='2026-10','As-of month beyond GT150 end')
  seg,reason=analyze_real(gt,topic,country,asof)
  if reason!='OK':
   skips.append({'topic_id':topic,'country_iso2':country,'as_of_month':asof,'reason':reason})
   continue
  X=(seg.value.to_numpy(dtype=np.float32)[None,None,:]/100.)
  md=pd.DataFrame({'topic_id':[topic],'country_iso2':[country],'as_of_month':[asof]})
  ft=opt.asof_features(X,md)
  score=float(artifact['model'].predict_proba(ft[artifact['features']])[:,1][0])
  qa=bool(opt.v2.quality_gate(X)[0])
  raw_status=str(opt.gate([score],[qa],artifact['threshold'])[0])
  external_status,msg=business_gate(raw_status,row)
  result=dict(row)
  # append instead of replacing model V2's original status or trajectory
  result['m3_persistence_v3']={
   'schema_version':'sillage_m3_v3_persistence_supplement_v1',
   'decision_6m_raw_statistical_model':raw_status,
   'decision_agent_secure':external_status,
   'score_not_calibrated':round(score,6),
   'quality_gate_24_months':qa,
   'observation_latest_month':asof,
   'model_sha256':opt.sha256(args.model),
   'source_gt_sha256':opt.SHA_GT,
   'evidence_normalization_scope':str(seg.normalization_scope_id.iloc[-1]),
   'evidence_source_url':str(seg.source_url.iloc[-1]),
   'rag_sentence_fr':msg,
   'horizon_months':6,
   'duration_exact_months_known':False,
   'confidence_calibrated':False,
   'requires_independent_validation':True,
   'cannot_claim':['sales','commercial_success','causal_propagation','trend_duration_beyond_6_months']}
  out.append(result)
 opt.check(len(out)+len(skips)==len(base),'Lost agent entries')
 args.out.mkdir(parents=True,exist_ok=False)
 (args.out/'agent_payloads_enrichis_v3.json').write_text(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
 tab=pd.DataFrame([{'topic_id':r['topic_id'],'country_iso2':r['country_iso2'],
      'as_of_month':r['as_of_month'],'decision_v3':r['m3_persistence_v3']['decision_agent_secure'],
      'raw_status_v3':r['m3_persistence_v3']['decision_6m_raw_statistical_model'],
      'score_non_calibre':r['m3_persistence_v3']['score_not_calibrated'],
      'm2_operational_gate':r.get('m2_context',{}).get('operational_gate')} for r in out])
 tab.to_csv(args.out/'agent_summary_enrichi_v3.csv',index=False,encoding='utf-8-sig')
 if skips:pd.DataFrame(skips).to_csv(args.out/'series_non_exploitables_v3.csv',index=False)
 summary={'status':'M3_V3_AGENT_REAL_DATA_INFERENCE_NO_REFIT','n_input_rows':len(base),
          'n_output_rows':len(out),'n_excluded_rows':len(skips),
          'operational_gates':tab.decision_v3.value_counts().to_dict(),
          'source_hashes':{'gt150':opt.sha256(args.gt),'v2_payload':opt.sha256(args.payloads),'v3_model':opt.sha256(args.model)},
          'test_opened':False,'m2_refit':False,'v1_v2_refit':False,'v3_refit':False,
          'warnings':['Only search interest, not commercial sales','V3 validation is development diagnostic','GT retrospective normalization'],
          'created_utc':datetime.now(timezone.utc).isoformat()}
 (args.out/'run_manifest.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)

if __name__=='__main__':
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--gt',type=Path,default=GT)
 ap.add_argument('--payloads',type=Path,default=PAYLOAD)
 ap.add_argument('--model',type=Path,default=V3_DIR/'modele_v3.joblib')
 ap.add_argument('--report',type=Path,default=V3_DIR/'rapport_v3.json')
 ap.add_argument('--out',type=Path,required=True)
 run(ap.parse_args())
