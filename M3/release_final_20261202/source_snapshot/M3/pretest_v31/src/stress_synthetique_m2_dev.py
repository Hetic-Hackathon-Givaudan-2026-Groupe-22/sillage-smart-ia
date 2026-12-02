#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""OPTIONAL out-of-distribution stress audit on M2 DEV400 synthetic history.

Neither TRAIN for M3 nor its final real evaluation. Does NOT read synthetic
RESERVE200, simulated futures or synthetic labels. Tests abstention behavior.
"""
from __future__ import annotations
import argparse,io,json,sys,zipfile
from pathlib import Path
import numpy as np
import pandas as pd
import joblib
M3=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(M3/'optimisation_v3'/'src'))
import optimiser_v3 as v3

FILES={
 'scenarios':'SILLAGE_M2_V4/validation_synthetique/jeu_synthetique_600_v1/data/developpement_400/scenarios_developpement_400.csv',
 'series':'SILLAGE_M2_V4/validation_synthetique/jeu_synthetique_600_v1/data/developpement_400/series_m2_developpement_400.csv'
}

def run(args):
 if args.out.exists():raise ValueError(f'OUTPUT EXISTS; refusal to overwrite: {args.out}')
 if not args.synthetic_zip.is_file() or not args.model.is_file():raise ValueError('Missing inputs')
 if v3.sha256(args.model)!=args.expected_model_sha:raise ValueError('Untrusted V3 model hash mismatch')
 with zipfile.ZipFile(args.synthetic_zip) as z:
  # Strictly whitelist DEV400; NEVER read RESERVE200 or simulated future.
  scenarios=pd.read_csv(io.BytesIO(z.read(FILES['scenarios'])),encoding='utf-8-sig')
  series=pd.read_csv(io.BytesIO(z.read(FILES['series'])),encoding='utf-8-sig',low_memory=False)
 if len(scenarios)!=400 or scenarios.topic_id.nunique()!=400:raise ValueError('Expected DEV400 scenarios only')
 if not scenarios.data_is_real.eq(False).all() or not series.is_synthetic.eq(True).all():
  raise ValueError('Synthetic data provenance guard failed')
 if series.period_start.str.slice(0,7).max()!='2026-10':raise ValueError('Synthetic DEV histories extend beyond as-of')
 artifact=joblib.load(args.model) # sha verified; TRUSTED project model only
 if artifact['schema']!='sillage_m3_v3_real_persistence_groupcv_v1':raise ValueError('Unexpected V3 schema')
 series['month']=series.period_start.str.slice(0,7)
 segments=[];metadata=[]
 for (topic,country),g in series.groupby(['topic_id','country_iso2']):
  g=g.sort_values('month').tail(24)
  if len(g)!=24 or g.month.iloc[-1]!='2026-10':continue
  series24=np.asarray(g.value,dtype=np.float32)
  if np.any(~np.isfinite(series24)) or (series24<0).any() or (series24>100).any():continue
  segments.append(series24/100)
  metadata.append((topic,country,'2026-10'))
 if not segments:raise ValueError('No valid DEV scenarios')
 xx=np.stack(segments)[:,None,:]
 md=pd.DataFrame(metadata,columns=['topic_id','country_iso2','as_of_month'])
 feat=v3.asof_features(xx,md)
 p=artifact['model'].predict_proba(feat[artifact['features']])[:,1]
 quality=v3.v2.quality_gate(xx)
 gates=v3.gate(p,quality,artifact['threshold'])
 allrows=md.copy();allrows['qa_eligible']=quality;allrows['raw_status']=gates
 allrows['score_uncalibrated']=p
 allrows=allrows.merge(scenarios[['topic_id','scenario_family','difficulty']],on='topic_id',validate='many_to_one')
 report=[]
 for family,g in allrows.groupby('scenario_family'):
  report.append({'scenario_family':family,'n_topic_country_rows':len(g),'n_topics':g.topic_id.nunique(),
                 'abstention_quality':int(g.raw_status.eq('ABSTENTION_QUALITE').sum()),
                 'review_uncertainty':int(g.raw_status.eq('REVUE_INCERTITUDE').sum()),
                 'directional_persist':int(g.raw_status.eq('PERSISTANCE_PROBABLE').sum()),
                 'directional_fade':int(g.raw_status.eq('ESSOUFFLEMENT_PROBABLE').sum()),
                 'fraction_withheld_from_direction':float(g.raw_status.isin(['ABSTENTION_QUALITE','REVUE_INCERTITUDE']).mean())})
 args.out.mkdir(parents=True,exist_ok=False)
 allrows.to_csv(args.out/'synthetic_DEV400_stress_diagnostics_NOT_REAL_VALIDATION.csv',index=False,encoding='utf-8-sig')
 pd.DataFrame(report).to_csv(args.out/'summary_by_synthetic_scenario_family.csv',index=False,encoding='utf-8-sig')
 json_report={'status':'M3_V31_OPTIONAL_SYNTHETIC_M2_DEV400_STRESS_ONLY',
              'n_dev400_topics':400,'n_dev400_country_series':len(allrows),
              'n_ambiguous_family_topics':int(scenarios.scenario_family.str.startswith('ambig_').sum()),
              'synthetic_futures_read':False,'synthetic_labels_read':False,
              'synthetic_RESERVE200_opened':False,'real_TEST23_opened':False,
              'model_training':False,'real_world_accuracy_claim':False,'scenario_summary':report,
              'notes':['DEV400 is not a real-world validation sample',
                       'Raw V3 scores are not calibrated and are not business probabilities',
                       'This only checks abstention/review under artificial patterns and may show domain shift']}
 (args.out/'rapport_stress_synthetique_M2_DEV400.json').write_text(json.dumps(json_report,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps(json_report,ensure_ascii=False,indent=2),flush=True)

if __name__=='__main__':
 a=argparse.ArgumentParser(description=__doc__)
 a.add_argument('--synthetic-zip',type=Path,required=True)
 a.add_argument('--model',type=Path,default=M3/'optimisation_v3'/'pretrained'/'real_train94_oof_v3'/'modele_v3.joblib')
 a.add_argument('--expected-model-sha',default='fd195c540c5f88b601f6e1989f141fb046b6952ba7f04eae9113a1de5e4dbdd9')
 a.add_argument('--out',type=Path,required=True)
 run(a.parse_args())
