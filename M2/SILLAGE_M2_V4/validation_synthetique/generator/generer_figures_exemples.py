#!/usr/bin/env python3
"""Apercus DEVELOPPMENT uniquement — n'ouvre pas la reserve de validation."""
import sys
from pathlib import Path
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
HERE=Path(__file__).resolve().parents[1]
source=HERE/'jeu_synthetique_600_v1/data/developpement_400'
figures=HERE/'figures'
figures.mkdir(exist_ok=True)
labels=pd.read_csv(source/'scenarios_developpement_400.csv')
raw=pd.read_csv(source/'series_m2_developpement_400.csv')
for family,g in labels.groupby('scenario_family',sort=True):
    topic=g.topic_id.iloc[0]
    rows=raw.loc[raw.topic_id==topic]
    fig,ax=plt.subplots(figsize=(10,4))
    for country,subset in rows.groupby('country_iso2'):
        subset=subset.sort_values('period_start')
        ax.plot(pd.to_datetime(subset.period_start),subset.value,label=country,linewidth=1.4)
    ax.set_title(f'{family} — {topic} (DEVELOPPEMENT, SYNTHETIQUE)')
    ax.set_ylabel('Indice relatif fictif (0–100)')
    ax.set_ylim(0,105)
    ax.set_xlabel('Mois')
    ax.grid(alpha=.25)
    ax.legend(ncol=5,fontsize=9)
    fig.tight_layout()
    target=figures/f'{family}.png'
    if target.exists():raise FileExistsError(target)
    fig.savefig(target,dpi=145)
    plt.close(fig)
print('Figures DEV créées :',len(list(figures.glob('*.png'))))
