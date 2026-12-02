"""Tests déterministes indépendants des données utilisateurs. Lancer: py -3.12 .../tests/test_v41_sanity.py"""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'v41'))
from run_v41 import AMBIGUITY_FEATURES, ambiguity_indicators, choose_threshold, qa_rules

dates=pd.date_range('2024-01-01',periods=36,freq='MS')
rows=[]
for topic,arr in [('steady',np.full(36,50.)),('weak',np.zeros(36)),('season',np.array([60. if i%12==5 else 4. for i in range(36)]))]:
 for market in ['FR','US','JP']:
  for dt,val in zip(dates,arr):rows.append({'topic_id':topic,'country_iso2':market,'date':dt,'value':val})
frame=ambiguity_indicators(pd.DataFrame(rows))
assert set(frame.topic_id)=={'steady','weak','season'}
assert np.isfinite(frame[AMBIGUITY_FEATURES].to_numpy(float)).all()
qa=qa_rules(frame)
assert qa[frame.topic_id.eq('weak').to_numpy()][0]=='ABSTENTION_QUALITE'
assert qa[frame.topic_id.eq('steady').to_numpy()][0]=='SIGNAL_ANALYSABLE'
y=np.array([0,0,1,1],bool);p=np.array([.01,.04,.89,.95])
sel,grid,status=choose_threshold(y,p,np.array([False]*4))
assert sel['recall_ambigue']==1 and sel['false_review_rate_clear']==0
assert status=='CRITERES_DEV_ATTEINTS'
print('V41_SANITY_OK: indicateurs, qualité, sélection du seuil, labels non requis')
