"""Tests unitaires sur petites series FABRIQUEES, jamais revendiquees comme GT150 reel."""
from __future__ import annotations
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import prepare_m3 as m


def fake_csv(tmp_path):
    dates=pd.date_range('2019-01-01','2026-10-01',freq='MS')
    names=[('train_a','TRAIN_UNLABELED'),('val_a','VALIDATION_HISTORICAL_LABELS'),('test_a','TEST_UNLABELED')]
    rec=[]
    for name,part in names:
        for i,d in enumerate(dates):
            rec.append({'topic_id':name,'country_iso2':'FR','period_start':d.strftime('%Y-%m-%d'),
                        'value':float(i%90),'is_synthetic':False,'data_status':m.EXPECTED_STATUS,
                        'normalization_scope_id':'demo_'+name,'source':'TEST_UNITAIRE_NON_REEL'})
    gt=tmp_path/'mock_GT.csv'; index=tmp_path/'mock_index.csv'
    pd.DataFrame(rec).to_csv(gt,index=False)
    pd.DataFrame([{'topic_id':a,'split':b} for a,b in names]).to_csv(index,index=False)
    return gt,index


def test_audit_and_no_future(tmp_path):
    gt_path,index_path=fake_csv(tmp_path)
    gt,idx,stats,audit=m.read_validate(gt_path,index_path,expected_release=False)
    assert audit['n_topics']==3 and audit['n_series']==3
    r,counts,drop=m.make_windows(gt,window=24,horizons=[1,3,6])
    train=r['train'][2]; val=r['validation'][2]
    assert set(train.topic_id)=={'train_a'}
    assert set(val.topic_id)=={'val_a'}
    assert set(counts)=={'1','3','6'} and all(x>0 for x in counts.values())
    assert train.target_month.max() <= '2024-10'
    assert val.as_of_month.min() >= '2024-11'
    assert val.target_month.max() <= '2025-10'
    assert all(train.target_value>=0) and all(val.target_value>=0)
    for split in ('train','validation'):
        X,y,meta=r[split]
        assert X.shape==(len(meta),1,24)
        assert y.shape==(len(meta),)
        # derniere observation d'entree egale baseline fournie
        assert np.allclose(X[:,-1,-1]*100.0,meta.baseline_last_value.to_numpy(),atol=1e-4)
        # target = asof+h, jamais asof inclus
        asof=pd.PeriodIndex(meta.as_of_month,freq='M')
        tgt=pd.PeriodIndex(meta.target_month,freq='M')
        assert all((t-a).n == int(h) for t,a,h in zip(tgt,asof,meta.horizon_months))
    dest=tmp_path/'run'
    manifest=m.serialize(dest,r,stats,audit,24,[1,3,6],counts,drop)
    assert manifest['test_labels_exported'] is False
    assert not list(dest.glob('test*'))
    assert (dest/'validation_w24.npz').exists()
    with pytest.raises(FileExistsError): m.serialize(dest,r,stats,audit,24,[1,3,6],counts,drop)


def test_refuses_synthetic_and_corrupted_series(tmp_path):
    gt_path,index_path=fake_csv(tmp_path)
    df=pd.read_csv(gt_path)
    df.loc[0,'is_synthetic']=True
    df.to_csv(gt_path,index=False)
    with pytest.raises(ValueError,match='synthetique'):m.read_validate(gt_path,index_path,expected_release=False)
    df.loc[0,'is_synthetic']=False
    df=df.drop(index=5)
    df.to_csv(gt_path,index=False)
    with pytest.raises(ValueError,match='discontinue'):m.read_validate(gt_path,index_path,expected_release=False)
