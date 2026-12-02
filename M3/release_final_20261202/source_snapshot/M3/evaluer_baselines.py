#!/usr/bin/env python3
"""M3 : metrics des baselines sur VALIDATION uniquement, sans ouvrir TEST."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
PRED_COLS={'last_value':'baseline_last_value','seasonal_12m':'baseline_seasonal_12m','moving_average_3m':'baseline_ma3'}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--run-id',default='phase1_gt150_w24_001')
    args=p.parse_args()
    if not args.run_id.replace('_','').replace('-','').isalnum():
        raise ValueError('Run ID invalide')
    d=HERE/'runs'/args.run_id
    manifest=json.loads((d/'manifest_phase1.json').read_text(encoding='utf-8'))
    if manifest['status']!='M3_PHASE1_BUILD_COMPLETE_TEST_UNOPENED':
        raise ValueError('Phase1 requise, TEST doit rester ferme')
    f=d/'validation_metadata.csv'
    df=pd.read_csv(f,encoding='utf-8-sig',low_memory=False)
    metrics=[]
    for h,group in df.groupby('horizon_months'):
        y=group.target_value.to_numpy(float)
        for model,col in PRED_COLS.items():
            pred=group[col].to_numpy(float)
            err=pred-y
            metrics.append({'horizon_months':int(h),'baseline':model,'n':int(len(y)),
                            'MAE_index_points':round(float(np.abs(err).mean()),6),
                            'RMSE_index_points':round(float(np.sqrt((err**2).mean())),6),
                            'BIAS_index_points':round(float(err.mean()),6)})
    result=pd.DataFrame(metrics).sort_values(['horizon_months','MAE_index_points']).reset_index(drop=True)
    dest=d/'baselines_validation.csv'
    if dest.exists():raise FileExistsError(f'Resultat deja present : {dest}')
    result.to_csv(dest,index=False,encoding='utf-8-sig')
    print('M3_BASELINES_VALIDATION_ONLY')
    print(result.to_string(index=False))
    print('Fichier :',dest)

if __name__=='__main__':main()
