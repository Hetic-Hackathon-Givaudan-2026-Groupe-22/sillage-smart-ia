import sys
from pathlib import Path
import numpy as np
import pandas as pd
import torch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from compare_pipeline import month_series,apply_policy


def test_24_months_no_future():
    d=pd.date_range('2024-11-01',periods=24,freq='MS')
    gt=pd.DataFrame({'topic_id':['a']*24,'country_iso2':['FR']*24,'date':d,'value':np.arange(24)+20})
    meta,x,h,exc=month_series(gt,{'a'},pd.Timestamp('2026-10-01'))
    assert x.shape==(3,1,24)
    assert len(meta)==3
    assert h.tolist()==[1,3,6]
    assert np.isclose(x[0,0,-1],.43)
    assert meta.target_month.tolist()==['2026-11','2027-01','2027-04']


def test_policy_no_change_of_visible_predictions():
    raw=pd.DataFrame({'topic_id':['a','a','b'],'country_iso2':['FR','US','FR'],
       'as_of_month':['2026-10']*3,'horizon_months':[1,1,1],
       'cnn_v1_prediction':[30.5,31.2,90.]})
    m2=pd.DataFrame({'topic_id':['a','b'],'classification':['tendance','buzz'],
       'operational_gate':['CLASSIFICATION_EXPLOITABLE_SOUS_RESERVE_VALIDATION_METIER','REVUE_AMBIGUITE'],
       'qa_signal':['SIGNAL_ANALYSABLE']*2,'as_of_month':['2026-10']*2})
    out=apply_policy(raw,m2)
    assert out.prediction_apres_gate.notna().sum()==2
    assert np.allclose(out.prediction_apres_gate.dropna(),[30.5,31.2])
    assert pd.isna(out.iloc[-1].prediction_apres_gate)
