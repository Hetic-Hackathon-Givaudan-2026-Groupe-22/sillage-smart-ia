"""Checks on real GT150 TRAIN/VALIDATION only. No synthetic data and no TEST."""
from pathlib import Path
import sys,json
import numpy as np
import pandas as pd
import pytest

M3=Path(__file__).resolve().parents[2]
P=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(P/'src'))
import optimiser_v3 as v3
import enrichir_agent_v3 as agent

PHASE1=M3/'runs'/'phase1_gt150_w24_001'
ART=P/'pretrained'/'real_train94_oof_v3'


def test_real_source_and_validation_alignment():
 data,manifest,_=v3.v2.load_phase1(PHASE1)
 assert manifest['datasets']['train']['n_topics']==94
 assert manifest['datasets']['validation']['n_topics']==30
 assert manifest['test_labels_exported'] is False
 assert manifest['test_predictions_computed'] is False
 assert manifest['source_gt_sha256']==v3.SHA_GT
 x=v3.asof_features(data['validation']['X'],data['validation']['md'])
 assert len(x)==744 and x.shape[1]==44
 assert np.isfinite(x.to_numpy()).all()
 assert data['validation']['qa'].sum()==484


def test_model_predictions_match_exported_real_validation():
 if not ART.is_dir():pytest.skip('V3 pretrained not extracted')
 data,_,_=v3.v2.load_phase1(PHASE1)
 model=agent.check_model(ART/'modele_v3.joblib',ART/'rapport_v3.json')
 val=data['validation']; x=v3.asof_features(val['X'],val['md']);p=model['model'].predict_proba(x[model['features']])[:,1]
 pred=v3.gate(p,val['qa'],model['threshold'])
 expected=pd.read_csv(ART/'predictions_validation_v3.csv',encoding='utf-8-sig')
 assert len(expected)==len(p)
 assert np.allclose(p,expected['score_v3_uncalibrated'],atol=1e-10)
 assert (pred==expected['decision_v3'].to_numpy()).all()
 report=json.loads((ART/'rapport_v3.json').read_text(encoding='utf-8'))
 assert report['test_opened'] is False
 assert report['validation_metrics']['n_accepted']==int(np.isin(pred,['PERSISTANCE_PROBABLE','ESSOUFFLEMENT_PROBABLE']).sum())


def test_agent_business_gate_never_overclaims_fading():
 old={'m2_context':{'operational_gate':'CLASSIFICATION_EXPLOITABLE_SOUS_RESERVE_VALIDATION_METIER'}}
 p,msg=agent.business_gate('ESSOUFFLEMENT_PROBABLE',old)
 assert p=='RISQUE_ESSOUFFLEMENT_A_VERIFIER' and 'vérification' in msg
 p,msg=agent.business_gate('PERSISTANCE_PROBABLE',old)
 assert p=='MAINTIEN_RELATIF_PROBABLE_6M'
 p,msg=agent.business_gate('PERSISTANCE_PROBABLE',{'m2_context':{'operational_gate':'REVUE_AMBIGUITE'}})
 assert p=='REVUE_M2_NON_VALIDEE'
