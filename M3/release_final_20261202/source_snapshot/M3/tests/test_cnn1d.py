"""Tests unitaires sans donnees privees ni lecture TEST."""
import sys
from pathlib import Path
import torch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from entrainer_cnn1d import CNN1DMultiHorizon,base_from_X,metrics_from_predictions
import numpy as np
import pandas as pd

def test_baseline_indexes_and_shapes():
    x=torch.arange(24,dtype=torch.float).reshape(1,1,24).repeat(3,1,1)/100
    h=torch.tensor([1,3,6])
    b=base_from_X(x,h)
    assert torch.allclose(b,torch.tensor([23,22,17],dtype=torch.float)/100,atol=1e-5)

def test_network_defaults_to_baseline():
    model=CNN1DMultiHorizon()
    x=torch.linspace(0,1,24).reshape(1,1,24).repeat(3,1,1)
    h=torch.tensor([1,3,6])
    out=model(x,h)
    assert out.shape==(3,)
    assert torch.allclose(out,base_from_X(x,h),atol=1e-6)

def test_metrics_expected():
    m=pd.DataFrame({'horizon_months':[1,3,6],'target_value':[20.,30.,40.],
      'baseline_last_value':[21.,0.,0.],'baseline_ma3':[0.,31.,0.],
      'baseline_seasonal_12m':[0.,0.,41.]})
    r=metrics_from_predictions(m,np.array([20,30,40]))
    assert len(r)==6
    assert (r.query('method=="cnn1d"').MAE_index_points==0).all()
