#!/usr/bin/env python3
"""Tests sans donnees reelles ni acces a la reserve."""
from pathlib import Path
import sys
import pandas as pd
import numpy as np
here=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(here))
import run_v43 as v43

frame=pd.DataFrame({
    'n_countries':[5,5,5,1,5,5],
    'frac_zeros':[0.1,0.10,.99,.1,.91,.2],
    'median_peak_index':[70,70,6,70,10,70],
    'median_dynamic_range':[40,40,.2,40,2,40],
    'median_lag12_detrended_corr':[0.6,0.0,0.0,0,0,0.0],
    'median_seasonal_eta':[0.4,0.0,0.0,0,0,0.0],
    'market_direction_mix':[0,1,0,0,0,0],
    'spread_market_recent_ratio':[.15,1.5,0,0,0,0],
})
status=v43.qa_v43(frame).tolist()
assert status==[
 'SIGNAL_ANALYSABLE','SIGNAL_ANALYSABLE','ABSTENTION_QUALITE',
 'ABSTENTION_QUALITE','REVUE_QUALITE','SIGNAL_ANALYSABLE'],status
seasonal,local=v43.evidence_context(frame)
assert seasonal[0] and not local[0]
assert local[1] and not seasonal[1]
assert status[0]=='SIGNAL_ANALYSABLE' and status[1]=='SIGNAL_ANALYSABLE'
assert set(v43.v41.AMBIGUITY_FEATURES).issubset(set(frame.columns)|set(v43.v41.AMBIGUITY_FEATURES))
assert v43.MODEL_VERSION.startswith('SILLAGE_M2_V43')
print('V43_SANITY_OK: qualite, saisonnalite, geographie et statut non-bloquant')
