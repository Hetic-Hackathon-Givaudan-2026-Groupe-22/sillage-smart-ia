"""Verify actually shipped M3 frozen model artifacts, not just filenames."""
from pathlib import Path
from agent1_release.settings import ROOT,V1_SHA,V3_SHA
from agent1_release.models_runtime import must_sha


def test_frozen_m3_v1_v3_weights_correct():
    p=ROOT/'M3/release_final_20261202/frozen_models'
    assert must_sha(p/'cnn_v1_frozen.pt',V1_SHA,'V1')==V1_SHA
    assert must_sha(p/'v3_hgb_frozen.joblib',V3_SHA,'V3')==V3_SHA


def test_frozen_v2_hash_matches_training_manifest():
    import json
    p=ROOT/'M3/release_final_20261202/frozen_models'
    mf=ROOT/'M3/persistance_v2/pretrained/rapport_validation_real.json'
    d=json.loads(mf.read_text(encoding='utf-8'))
    assert must_sha(p/'cnn_v2_persistence_frozen.pt',d['selected_model_weights_sha256'],'V2')
    assert must_sha(p/'v2_logistic_portable_frozen.json',d['logistic_baseline_portable_json_sha256'],'V2 LR')


def test_real_v1_v2_v3_loading_without_refit():
    import sys,torch
    path=ROOT/'M3'
    sys.path.insert(0,str(path))
    sys.path.insert(0,str(path/'persistance_v2/src'))
    sys.path.insert(0,str(path/'optimisation_v3/src'))
    import predict_agent as src
    import enrichir_agent_v3 as source_v3
    p=ROOT/'M3/release_final_20261202/frozen_models'
    v2,lr,v1,report=src.load_trusted_models(
        p/'cnn_v2_persistence_frozen.pt',p/'v2_logistic_portable_frozen.json',
        path/'persistance_v2/pretrained/rapport_validation_real.json',p/'cnn_v1_frozen.pt')
    m3=source_v3.check_model(p/'v3_hgb_frozen.joblib',
        path/'optimisation_v3/pretrained/real_train94_oof_v3/rapport_v3.json')
    assert not v2.training and not v1.training
    assert m3['model'].n_features_in_==len(m3['features'])
