#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SILLAGE M3 / Phase 2 - CNN 1D multihorizon, validation reelle sans ouvrir TEST.

Usage a la racine sillage-ia :
  py -3.12 M3/entrainer_cnn1d.py --phase1-run phase1_gt150_w24_001 --run-id cnn_w24_v1

Le modele combine extraction convolutionnelle et residual de la meilleure baseline
par horizon; M2/M1 volontairement absents pour eviter des features retroactives.
Pas de fit sur VALIDATION ni TEST; les poids sont selectionnes par MAE validation.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import random
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

try:
    import torch
    from torch import nn
    from torch.utils.data import DataLoader, TensorDataset
except ImportError as exc:
    raise SystemExit('PyTorch manque : installer avec py -3.12 -m pip install torch') from exc

HERE = Path(__file__).resolve().parent
HORIZONS = (1, 3, 6)
EXPECTED_SOURCE_GT = 'c52ad6010a4854543a217005af00c1e66829b7e5e776245da76e1fa97d751c13'
SEED=42

def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024),b''):
            h.update(chunk)
    return h.hexdigest()

def base_from_X(X: torch.Tensor, h:torch.Tensor) -> torch.Tensor:
    """Baselines basées UNIQUEMENT sur l'historique [t-23,..,t]."""
    if X.ndim!=3 or X.shape[1:]!=(1,24):
        raise ValueError(f'X attendu (N,1,24), reçu {tuple(X.shape)}')
    if h.ndim!=1 or h.shape[0]!=X.shape[0]:
        raise ValueError('Horizon shape mismatch')
    if not torch.all((h==1)|(h==3)|(h==6)):
        raise ValueError('Horizon uniquement 1/3/6')
    last=X[:,0,-1]
    ma3=X[:,0,-3:].mean(dim=-1)
    # gather ne crée aucune observation future; h=1 -> -12, h=3 -> -10, h=6 -> -7.
    seasonal_index=(X.shape[-1]-12+(h.long()-1)).unsqueeze(1)
    seasonal=X[:,0,:].gather(dim=1,index=seasonal_index).squeeze(1)
    return torch.where(h==1,last,torch.where(h==3,ma3,seasonal))

class CNN1DMultiHorizon(nn.Module):
    def __init__(self):
        super().__init__()
        self.encoder=nn.Sequential(
            nn.Conv1d(1,16,kernel_size=5,padding=2),nn.ReLU(),
            nn.Conv1d(16,32,kernel_size=3,padding=1),nn.ReLU(),
            nn.AdaptiveAvgPool1d(6),nn.Flatten(),
        )
        self.head=nn.Sequential(
            nn.Linear(32*6+3+4,32),nn.ReLU(),
            nn.Linear(32,16),nn.ReLU(),
            nn.Linear(16,1),
        )
        nn.init.zeros_(self.head[-1].weight)
        nn.init.zeros_(self.head[-1].bias)
    def forward(self,X,h):
        conv=self.encoder(X)
        onehot=torch.stack([h==v for v in HORIZONS],dim=1).to(X.dtype)
        seasonal_index=(X.shape[-1]-12+(h.long()-1)).unsqueeze(1)
        seasonal=X[:,0,:].gather(1,seasonal_index).squeeze(1)
        stats=torch.stack([X[:,0,-1],X[:,0,-3:].mean(-1),seasonal,X[:,0,:].std(dim=1,unbiased=False)],dim=1)
        residual=.30*torch.tanh(self.head(torch.cat([conv,onehot,stats],dim=1)).squeeze(1))
        return base_from_X(X,h)+residual

def load_phase1(phase1:Path):
    mf=phase1/'manifest_phase1.json'
    if not mf.exists():raise FileNotFoundError(mf)
    meta=json.loads(mf.read_text(encoding='utf-8'))
    if meta['status']!='M3_PHASE1_BUILD_COMPLETE_TEST_UNOPENED' or meta['source_gt_sha256']!=EXPECTED_SOURCE_GT:
        raise ValueError('Manifest phase1 ou provenance GT150 incorrects. STOP.')
    if meta['window_months']!=24 or tuple(meta['horizons_months'])!=HORIZONS:
        raise ValueError('Ce CNN requiert fenetre 24, horizons 1/3/6')
    if meta['test_labels_exported'] or meta['test_predictions_computed'] or meta['model_m2_used']:
        raise ValueError('Manifest incompatible avec validation protegeant TEST et M2')
    parts={};hashes={'manifest_phase1':digest(mf)}
    for split in ('train','validation'):
        npz=phase1/f'{split}_w24.npz'; csv=phase1/f'{split}_metadata.csv'
        d=np.load(npz,allow_pickle=False)
        X=d['X']; y=d['y']; h=d['horizons']
        md=pd.read_csv(csv,encoding='utf-8-sig',low_memory=False)
        if X.shape!=(len(md),1,24) or y.shape!=(len(md),) or h.shape!=(len(md),):
            raise ValueError(f'Dimensions incompatibles {split}')
        if not np.all(np.isfinite(X)) or not np.all(np.isfinite(y)) or np.any((X<0)|(X>1)):
            raise ValueError(f'Valeurs invalides {split}')
        if not np.array_equal(h,md.horizon_months.to_numpy()):
            raise ValueError(f'Ordre horizons incoherent {split}')
        if not np.allclose(y*100,md.target_value.to_numpy(),atol=1e-4):
            raise ValueError(f'Ordre cibles incoherent {split}')
        if (np.max(np.abs(X[:,0,-1]*100-md.baseline_last_value.to_numpy()))>1e-4):
            raise ValueError(f'Alignement baseline X invalide {split}')
        if md.duplicated(['topic_id','country_iso2','as_of_month','horizon_months']).any():
            raise ValueError(f'Doublons {split}')
        if not (md.split==split).all():raise ValueError(f'Split invalide {split}')
        dates=pd.to_datetime(md.as_of_month+'-01');targets=pd.to_datetime(md.target_month+'-01')
        deltam=(targets.dt.year-dates.dt.year)*12+targets.dt.month-dates.dt.month
        if not np.array_equal(deltam,md.horizon_months):raise ValueError(f'Fuite ou horizon mal aligne {split}')
        if split=='train' and md.target_month.max()>'2024-10':raise ValueError('Train cible apres cutoff')
        if split=='validation' and (md.as_of_month.min()<'2024-11' or md.target_month.max()>'2025-10'):
            raise ValueError('Validation hors periode')
        if set(md.horizon_months)!=set(HORIZONS):raise ValueError('Horizon absent')
        if len(md)!=meta['datasets'][split]['n_windows'] or md.topic_id.nunique()!=meta['datasets'][split]['n_topics']:
            raise ValueError(f'Effectifs {split} differents du manifeste')
        parts[split]=(torch.from_numpy(X.copy()).float(),torch.from_numpy(y.copy()).float(),torch.from_numpy(h.copy()).long(),md)
        hashes[f'{split}_npz']=digest(npz)
        hashes[f'{split}_metadata']=digest(csv)
    if set(parts['train'][3].topic_id)&set(parts['validation'][3].topic_id):
        raise ValueError('Fuite concept train/validation')
    if parts['train'][3].topic_id.nunique()!=94 or parts['validation'][3].topic_id.nunique()!=30:
        raise ValueError('Concepts inattendus')
    return parts,meta,hashes

def predict(model, X,h,batch=2048):
    model.eval();a=[]
    with torch.inference_mode():
        for i in range(0,len(X),batch):
            a.append(model(X[i:i+batch],h[i:i+batch]).clamp(0,1).cpu().numpy())
    return np.concatenate(a)

def metrics_from_predictions(md, pred100):
    ans=[]
    for h in HORIZONS:
        take=md.horizon_months.eq(h).to_numpy()
        ref=md.loc[take]
        baseline={1:'baseline_last_value',3:'baseline_ma3',6:'baseline_seasonal_12m'}[h]
        yy=ref.target_value.to_numpy(float)
        for method,arr in [('cnn1d',pred100[take]),('best_simple_baseline',ref[baseline].to_numpy(float))]:
            err=arr-yy
            ans.append({'horizon_months':h,'method':method,'n':int(len(yy)),
                    'MAE_index_points':float(np.abs(err).mean()),
                    'RMSE_index_points':float(np.sqrt(np.square(err).mean())),
                    'BIAS_index_points':float(err.mean())})
    return pd.DataFrame(ans)

def bootstrap_improvements_by_topic(md, n_rep=3000):
    """Intervalle descriptif de l'amelioration MAE, resampling par concept (validation)."""
    result=[]
    for h in HORIZONS:
        m=md.loc[md.horizon_months.eq(h)].copy()
        m['improvement']=(m.best_simple_baseline-m.target_value).abs()-(m.cnn1d_prediction-m.target_value).abs()
        grouped=m.groupby('topic_id').improvement.agg(['sum','count'])
        sumg=grouped['sum'].to_numpy(float)
        ng=grouped['count'].to_numpy(float)
        rng=np.random.default_rng(SEED+h)
        ix=rng.integers(0,len(grouped),(n_rep,len(grouped)))
        bootstrap=(sumg[ix].sum(axis=1)/ng[ix].sum(axis=1))
        result.append({'horizon_months':h,'n_topics':int(len(grouped)),
            'delta_MAE_index_points':float(m.improvement.mean()),
            'bootstrap_topic_CI95_low':float(np.percentile(bootstrap,2.5)),
            'bootstrap_topic_CI95_high':float(np.percentile(bootstrap,97.5)),
            'topics_with_positive_delta':int((grouped['sum']>0).sum()),
            'note':'CI descriptive a posteriori, pas une preuve de generalisation prospective'})
    return pd.DataFrame(result)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--phase1-run',default='phase1_gt150_w24_001')
    ap.add_argument('--run-id',default='cnn_w24_v1')
    ap.add_argument('--epochs',type=int,default=20)
    ap.add_argument('--patience',type=int,default=5)
    ap.add_argument('--batch-size',type=int,default=512)
    ap.add_argument('--lr',type=float,default=.001)
    args=ap.parse_args()
    for name in ('phase1_run','run_id'):
        v=getattr(args,name)
        if not v or not v.replace('_','').replace('-','').isalnum():raise ValueError(f'{name} doit etre simple')
    if not (2<=args.epochs<=150 and 1<=args.patience<=args.epochs and 32<=args.batch_size<=4096):
        raise ValueError('epochs, patience ou batch-size incorrect')
    dest=HERE/'runs'/args.run_id
    if dest.exists():raise FileExistsError(f'Run existe, ne jamais ecraser: {dest}')
    data,meta,hashes=load_phase1(HERE/'runs'/args.phase1_run)
    Xtr,ytr,htr,mtr=data['train'];Xva,yva,hva,mva=data['validation']
    random.seed(SEED);np.random.seed(SEED);torch.manual_seed(SEED)
    torch.set_num_threads(min(2,torch.get_num_threads()))
    torch.use_deterministic_algorithms(True)
    model=CNN1DMultiHorizon()
    opt=torch.optim.AdamW(model.parameters(),lr=args.lr,weight_decay=.0001)
    loader=DataLoader(TensorDataset(Xtr,ytr,htr),batch_size=args.batch_size,shuffle=True,
            generator=torch.Generator().manual_seed(SEED),num_workers=0)
    history=[];best_epoch=None;best=float('inf');best_state=None
    for ep in range(1,args.epochs+1):
        model.train();sum_loss=0.0
        for xb,yb,hb in loader:
            opt.zero_grad()
            pred=model(xb,hb)
            loss=nn.functional.smooth_l1_loss(pred,yb,beta=.07)
            loss.backward()
            opt.step()
            sum_loss+=float(loss.item())*len(xb)
        valpred=predict(model,Xva,hva)*100
        mae=float(np.abs(valpred-mva.target_value.to_numpy()).mean())
        history.append({'epoch':ep,'train_smoothl1_loss':sum_loss/len(Xtr),'validation_MAE_all_index_points':mae})
        print(f'Epoch {ep:02d}: MAE validation globale {mae:.5f}',flush=True)
        if mae<best-1e-5:
            best=mae;best_epoch=ep;best_state=copy.deepcopy(model.state_dict())
        if ep-best_epoch>=args.patience:
            print('Early stopping',flush=True);break
    model.load_state_dict(best_state)
    preds=predict(model,Xva,hva)*100
    valmeta=mva.copy()
    valmeta['cnn1d_prediction']=preds
    bestref=np.where(mva.horizon_months.eq(1),mva.baseline_last_value,
             np.where(mva.horizon_months.eq(3),mva.baseline_ma3,mva.baseline_seasonal_12m))
    valmeta['best_simple_baseline']=bestref
    scores=metrics_from_predictions(mva,preds)
    metrics_countries=[]
    for (country,h),g in valmeta.groupby(['country_iso2','horizon_months'],sort=True):
        y=g.target_value.to_numpy(float)
        for met,col in [('cnn1d','cnn1d_prediction'),('baseline','best_simple_baseline')]:
            err=g[col].to_numpy(float)-y
            metrics_countries.append({'country_iso2':country,'horizon_months':int(h),'method':met,
                         'n':int(len(g)),'MAE_index_points':float(np.abs(err).mean())})
    deltas={str(h):float(scores.query('horizon_months == @h and method == "best_simple_baseline"').MAE_index_points.iloc[0]-scores.query('horizon_months == @h and method == "cnn1d"').MAE_index_points.iloc[0]) for h in HORIZONS}
    dest.mkdir(parents=True,exist_ok=False)
    torch.save(best_state,dest/'cnn1d_multihorizon_w24_state_dict.pt')
    pd.DataFrame(history).to_csv(dest/'historique_entrainement.csv',index=False)
    scores.to_csv(dest/'metriques_validation.csv',index=False)
    pd.DataFrame(metrics_countries).to_csv(dest/'metriques_par_pays_validation.csv',index=False)
    bootstrap=bootstrap_improvements_by_topic(valmeta)
    bootstrap.to_csv(dest/'bootstrap_concepts_validation.csv',index=False)
    valmeta.to_csv(dest/'predictions_validation.csv',index=False,encoding='utf-8-sig')
    report={'status':'M3_CNN1D_VAL_REAL_COMPLETE_TEST_UNOPENED',
            'model':'CNN1DMultiHorizon_24months+residual_best_baseline',
            'date_utc':datetime.now(timezone.utc).isoformat(),'source_gt_sha256':EXPECTED_SOURCE_GT,
            'n_train':len(Xtr),'n_val':len(Xva),'train_topics':mtr.topic_id.nunique(),
            'validation_topics':mva.topic_id.nunique(),'test_opened':False,
            'm2_used':False,'m1_used':False,'best_epoch_selected_on_validation':best_epoch,
            'epochs_executed':len(history),'best_val_mae_overall':best,
            'delta_MAE_baseline_minus_cnn_by_horizon':deltas,
            'inputs_sha256':hashes,
            'model_state_dict_sha256':digest(dest/'cnn1d_multihorizon_w24_state_dict.pt'),
            'limitations':['Les series GT sont normalisees retrospectivement sur une plage incluant le futur.',
                           '53k fenetres se recouvrent: pas 53k exemples independants.',
                           'Validation sur concepts distincts; non equivalente a deployment prospectif.',
                           'Selection des epoques sur validation => scores de validation non independants du choix du modele.',
                           'M2 et M1 ne sont pas inclus dans cet apprentissage: future ablation uniquement avec donnees as-of.',
                           'Aucune performance commerciale verifiee.']}
    (dest/'manifest_phase2_cnn.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    print('\n== COMPARAISON VALIDATION (points GT index) ==')
    print(scores.to_string(index=False,float_format=lambda x:f'{x:.4f}'))
    print(json.dumps({k:report[k] for k in ('status','best_epoch_selected_on_validation','delta_MAE_baseline_minus_cnn_by_horizon','test_opened','m2_used')},ensure_ascii=False,indent=2))
    print('Fichiers:',dest)

if __name__=='__main__':main()
