# These tests use genuine GT150 TRAIN/VALIDATION files already delivered by the user.
# No fabricated/synthetic evaluation data; no TEST/held-out labels accessed.
import hashlib,json,sys
from pathlib import Path
import numpy as np
import torch

HERE=Path(__file__).resolve().parents[1]
M3=HERE.parents[0]
sys.path.insert(0,str(HERE/'src'))
import persistence_v2 as v2


def test_real_data_and_frozen_models():
 p=M3/'runs/phase1_gt150_w24_001'
 assert p.is_dir(),f'Missing required real Phase1 dataset: {p}'
 d,m,hashes=v2.load_phase1(p)
 a,b=d['train'],d['validation']
 assert len(a['X'])==16605 and len(b['X'])==744
 assert a['md'].topic_id.nunique()==94 and b['md'].topic_id.nunique()==30
 assert not (set(a['md'].topic_id)&set(b['md'].topic_id))
 assert (a['md'].target_month<='2024-10').all()
 assert (b['md'].target_month<='2025-10').all()
 assert np.isfinite(a['Y']).all() and np.isfinite(b['Y']).all()
 assert np.allclose(b['Y'][:,-1],b['md'].target_value.to_numpy(),atol=1e-4)
 assert int(a['qa'].sum())==8497 and int(b['qa'].sum())==484
 assert int(b['labels'][b['qa']].sum())==393


def test_real_weights_and_scores_are_reproducible():
 d,_,_=v2.load_phase1(M3/'runs/phase1_gt150_w24_001')
 manifest_path=HERE/'pretrained/rapport_validation_real.json'
 manifest=json.loads(manifest_path.read_text(encoding='utf8'))
 weights=HERE/'pretrained/modele_persistence_6m_cnn_v2_state_dict.pt'
 linearpath=HERE/'pretrained/baseline_persistence_logistic_portable.json'
 assert v2.digest(weights)==manifest['selected_model_weights_sha256']
 assert v2.digest(linearpath)==manifest['logistic_baseline_portable_json_sha256']
 cfg=manifest['chosen_hyperparams']
 net=v2.PersistenceCNN(cfg['width'],cfg['dropout'])
 net.load_state_dict(torch.load(weights,map_location='cpu',weights_only=True))
 d=d['validation']
 futures,cnn=v2.infer(net,d['X'])
 linear=json.loads(linearpath.read_text(encoding='utf8'))
 lr=v2.infer_linear_json(d['X'],linear)
 gates=v2.consensus_gate(cnn,lr,d['qa'])
 assert futures.shape==(744,6)
 assert np.all((futures>=0)&(futures<=100))
 assert len(gates)==744
 assert int(np.isin(gates,['PERSISTANCE_PROBABLE','ESSOUFFLEMENT_PROBABLE']).sum())==239
 assert int((gates=='ABSTENTION_QUALITE').sum())==260
 assert int((gates=='REVUE_INCERTITUDE').sum())==245
