"""Strictly REAL, already-opened VALIDATION30 replay. Never reads TEST23 outcomes.

Run from the root of the local sillage-ia checkout. No synthetic fixtures.
"""
from pathlib import Path
import importlib.util
import numpy as np
import pandas as pd
import torch

M3=Path(__file__).resolve().parents[2]
P=M3/'test23_final'/'src'/'test23.py'
spec=importlib.util.spec_from_file_location('test23_frozen',P)
mod=importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def real_val():
    p=M3/'runs'/'phase1_gt150_w24_001'
    data=np.load(p/'validation_w24.npz',allow_pickle=False)
    md=pd.read_csv(p/'validation_metadata.csv',encoding='utf-8-sig')
    assert len(md)==3224 and md.topic_id.nunique()==30
    assert set(md.split)=={'validation'}
    assert md.target_month.max()<='2025-10'
    assert not md.topic_id.isin([]).any()
    return data['X'],data['horizons'],md


def test_frozen_hashes_and_reports():
    # Streaming original GT source SHA is allowed, but never pulls TEST values as features.
    h=mod.files_hashes()
    for key,sha in mod.EXPECTED_HASHES.items():
        assert h[key]==sha
    assert mod.phase1_no_test_proof()==mod.EXPECTED_PHASE1
    assert mod.check_reports()['v3_model_name']=='HGB_15'


def test_reproduce_v1_numeric_from_real_validation():
    X, hs, md=real_val()
    _torch,m1,predict_v1,*_=mod.import_models()
    p=predict_v1(m1,torch.from_numpy(X).float(),torch.from_numpy(hs).long())*100
    reference=pd.read_csv(mod.PINNED_FILES['v1_validation_reference'],encoding='utf-8-sig')
    assert len(reference)==len(p)
    assert np.array_equal(reference.horizon_months.to_numpy(int),hs)
    assert np.max(np.abs(p-reference.cnn1d_prediction.to_numpy(float)))<1e-3
    assert mod.sha256(mod.PINNED_FILES['v1_validation_reference'])==mod.EXPECTED_HASHES['v1_validation_reference']
    replay=mod.reproduce_v1_from_frozen_validation()
    assert replay['status']=='V1_ORIGINAL_REFERENCE_REPRODUCED'
    assert replay['max_absolute_reference_difference']<1e-3


def test_reproduce_v3_gates_from_real_validation():
    X,hs,md=real_val()
    models=mod.import_models()
    art=models[6];v3=models[7];v2=models[4]
    mask=hs==6
    ft=v3.asof_features(X[mask],md.loc[mask].reset_index(drop=True))
    p=art['model'].predict_proba(ft[art['features']])[:,1]
    qa=v2.quality_gate(X[mask])
    gates=v3.gate(p,qa,art['threshold'])
    reference=pd.read_csv(M3/'optimisation_v3'/'pretrained'/'real_train94_oof_v3'/'predictions_validation_v3.csv',encoding='utf-8-sig')
    assert len(reference)==744
    assert np.allclose(p,reference.score_v3_uncalibrated.to_numpy(float),atol=1e-8)
    assert np.array_equal(gates,reference.decision_v3.to_numpy(str))
    assert np.array_equal(qa,reference.quality_eligible.to_numpy(bool))


def test_safety_metrics_do_not_invent_negatives():
    # Test on real existing VAL rows, including actual imbalanced class distribution.
    X,hs,md=real_val()
    mask=hs==6
    reference=pd.read_csv(M3/'optimisation_v3'/'pretrained'/'real_train94_oof_v3'/'predictions_validation_v3.csv',encoding='utf-8-sig')
    m=mod.metrics_safe(reference.true_persistence_observed_6m_PROXY.to_numpy(int),
                       reference.score_v3_uncalibrated.to_numpy(float),
                       reference.decision_v3.to_numpy(str),
                       reference.quality_eligible.to_numpy(bool))
    assert m['n_all']==744
    assert m['n_quality_eligible']==484
    assert m['n_accepted']==291
    assert abs(m['accuracy_accepted']-.9209621993127147)<1e-8
