#!/usr/bin/env python3
"""SILLAGE M2 V4 — generateur autonome de stress tests synthetiques v1.

Conception sans lire les predictions, scores, seuils, poids ni sorties M2.
La classe des concepts est imposee par la famille de PROCESSUS GENERATEUR.
La base synthetique ne prouve pas la validite commerciale sur du reel.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import math
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

SEED = 20261201
MONTHS = [f'{2019 + (m // 12):04d}-{1 + (m % 12):02d}-01' for m in range(94)]
FUTURE_MONTHS = [f'{2019 + (m // 12):04d}-{1 + (m % 12):02d}-01' for m in range(94,106)]
COUNTRIES = ('FR','US','JP','KR','AE')
GENERATOR_VERSION = 'SILLAGE_SYNTH_V1_20261201'
FAMILIES = (
    ('buzz_pic_chute', 'buzz', 60, 20),
    ('buzz_rebonds_declin', 'buzz', 60, 20),
    ('buzz_repli_lent', 'buzz', 60, 20),
    ('tendance_progressive', 'tendance', 60, 20),
    ('tendance_plateau', 'tendance', 60, 20),
    ('tendance_pic_socle', 'tendance', 60, 20),
    ('ambig_saisonnier', 'indetermine', 14, 26),
    ('ambig_signal_faible', 'indetermine', 13, 27),
    ('ambig_divergence_pays', 'indetermine', 13, 27),
)
CSV_HEADER = [
 'topic_id','country_iso2','period_start','value','normalization_scope_id',
 'source','source_url','query_original','batch_id','is_synthetic','data_status'
]
META_HEADER = [
 'topic_id','split','expected_label','scenario_family','n_countries',
 'generator_version','seed','difficulty','index_definition','truth_basis',
 'data_is_real','eligible_for_real_world_accuracy'
]


def digest(path: Path)->str:
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for part in iter(lambda:f.read(1<<20),b''):
            h.update(part)
    return h.hexdigest()


def sigmoid(x):
    return 1.0/(1.0+np.exp(-np.clip(x,-50,50)))


def pulse(t, center, spread, amplitude):
    return amplitude*np.exp(-0.5*((t-center)/spread)**2)


def base_process(family:str, rng:np.random.Generator, *, challenge:bool, role:str='default')->np.ndarray:
    """Latent 106m (94 observes + 12 futurs reserves): no model features, labels, or formula in this function.

    All parameters sampled independently from M2. Challenge distribution includes
    stronger noise/seasonality, late changes, reduced contrast, shorter plateau.
    """
    t=np.arange(106,dtype=float)
    level=rng.uniform(1.0,8.5)
    if family=='buzz_pic_chute':
        peak=rng.uniform(26,75 if challenge else 65)
        spread=rng.uniform(5 if challenge else 3, 15 if challenge else 10)
        signal=level+pulse(t,peak,spread,rng.uniform(38,95))
        if challenge:
            signal+=rng.uniform(4,14)*np.exp(-np.maximum(t-peak,0)/rng.uniform(14,28))*(t>=peak)
    elif family=='buzz_rebonds_declin':
        p1=rng.uniform(13,42)
        p2=rng.uniform(max(p1+13,46),77 if challenge else 68)
        signal=level+pulse(t,p1,rng.uniform(4,10),rng.uniform(30,85))
        signal+=pulse(t,p2,rng.uniform(4,11),rng.uniform(30,85))
        if challenge:
            signal+=pulse(t,rng.uniform(75,87),rng.uniform(2,5),rng.uniform(5,16))
    elif family=='buzz_repli_lent':
        peak=rng.uniform(25,54 if not challenge else 65)
        rise=rng.uniform(3,8)
        plateau=pulse(t,peak,rise,rng.uniform(20,65))
        tail=(t>=peak)*rng.uniform(43,85)*np.exp(-np.maximum(t-peak,0)/rng.uniform(13,24 if not challenge else 33))
        signal=level+plateau+tail
    elif family=='tendance_progressive':
        center=rng.uniform(24,54 if not challenge else 69)
        speed=rng.uniform(7,15 if not challenge else 21)
        signal=level+rng.uniform(36,80)*sigmoid((t-center)/speed)
        signal+=rng.uniform(-0.02,0.06)*t
    elif family=='tendance_plateau':
        center=rng.uniform(20,49 if not challenge else 63)
        signal=level+rng.uniform(40,84)*sigmoid((t-center)/rng.uniform(4,12 if not challenge else 17))
        # level must remain at the end; small waves do not cancel persistence
        signal+=rng.uniform(2,7)*np.sin(t*2*np.pi/18+rng.uniform(0,6))
    elif family=='tendance_pic_socle':
        center=rng.uniform(20,54 if not challenge else 69)
        durable=rng.uniform(25,63)
        after=sigmoid((t-(center-3))/rng.uniform(3,8))
        signal=level+durable*after
        signal+=pulse(t,center,rng.uniform(2.5,7),rng.uniform(45,110))
    elif family=='ambig_saisonnier':
        signal=rng.uniform(9,23)+rng.uniform(15,38)*(np.sin(2*np.pi*t/12+rng.uniform(0,6))**2)
        signal+=pulse(t,rng.uniform(27,72),rng.uniform(2,5),rng.uniform(4,16))
    elif family=='ambig_signal_faible':
        # quasi zero after simulated censoring; no reliable buzz/trend truth
        signal=rng.uniform(0.0,0.9)+pulse(t,rng.uniform(18,80),rng.uniform(1,5),rng.uniform(0,5))
    elif family=='ambig_divergence_pays':
        if role=='growth':
            signal=base_process('tendance_plateau',rng,challenge=challenge)
        else:
            signal=base_process('buzz_pic_chute',rng,challenge=challenge)
    else:
        raise ValueError(f'famille inconnue: {family}')
    return np.maximum(signal,0.0)


def market_values(latent:np.ndarray, family:str, rng:np.random.Generator, *, challenge:bool)->np.ndarray:
    t=np.arange(len(latent),dtype=float)
    # Each country represents an independently normalized relative index.
    lag=int(rng.integers(-5,6 if not challenge else 13))
    x=np.interp(t-lag,t,latent,left=float(latent[0]),right=float(latent[-1]))
    x=x*rng.uniform(0.6,1.4)
    # Temporary country-specific noise, seasonality and event shock.
    seasonal_strength=rng.uniform(0,0.13 if not challenge else 0.28)
    x=x*(1+seasonal_strength*np.sin(2*np.pi*t/12+rng.uniform(0,2*np.pi)))
    if rng.random()< (0.24 if not challenge else 0.52):
        x+=pulse(t,rng.uniform(10,88),rng.uniform(1.0,3.5),rng.uniform(2,20 if not challenge else 34))
    white=rng.normal(0,rng.uniform(0.8,3.3 if not challenge else 6.0),len(t))
    ar=np.zeros(len(t))
    rho=rng.uniform(.2,.72)
    for i in range(1,len(t)):
        ar[i]=rho*ar[i-1]+white[i]
    x=np.maximum(x+ar,0)
    # Per-query/country relative scaling using OBSERVED 94m ONLY (no lookahead).
    if family=='ambig_signal_faible':
        x=np.clip(x,0,9)
        x[x<rng.uniform(3.0,7.0)]=0
        # Some genuinely sparse countries remain all zeros: intentional test of QA.
        if rng.random()<.35: x[:]=0
    else:
        max_index=rng.uniform(65 if not challenge else 39,100)
        x=max_index*x/max(np.max(x[:94]),1e-9)
        # Quantization/censoring: Google Trends can produce many zero indices.
        censor=rng.uniform(0,2.7 if not challenge else 7.5)
        x[x<censor]=0
    return np.rint(np.clip(x,0,100)).astype(int)


def generate(out:Path, seed:int=SEED)->dict:
    if out.exists():
        raise FileExistsError(f'Refus d\'ecraser le dossier existant : {out}')
    if sum(row[2] for row in FAMILIES)!=400 or sum(row[3] for row in FAMILIES)!=200:
        raise AssertionError('Repartition incorrecte')
    rng=np.random.default_rng(seed)
    # Family allocation is shuffled within each split, and topic ids give no label.
    assignments=[]
    for family,label,n_dev,n_res in FAMILIES:
        assignments.extend([('developpement_400',family,label)]*n_dev)
        assignments.extend([('reserve_200',family,label)]*n_res)
    rng.shuffle(assignments)
    # Prevent splitting information across two datasets with shared IDs.
    out.mkdir(parents=True,exist_ok=False)
    data_dir=out/'data'
    dev=data_dir/'developpement_400'; reserved=data_dir/'reserve_200'
    dev.mkdir(parents=True); reserved.mkdir(parents=True)
    paths={
        'developpement_400': dev/'series_m2_developpement_400.csv',
        'reserve_200': reserved/'series_m2_reserve_200.csv',
    }
    lbl_paths={
        'developpement_400': dev/'labels_developpement_400.csv',
        'reserve_200': reserved/'NE_PAS_OUVRIR_AVANT_GEL_labels_reserve_200.csv',
    }
    future_paths={
        'developpement_400': dev/'FUTUR_SIMULE_12M_developpement.csv',
        'reserve_200': reserved/'NE_PAS_OUVRIR_AVANT_GEL_futur_simule_12M_reserve.csv',
    }
    meta_paths={
        'developpement_400':dev/'scenarios_developpement_400.csv',
        'reserve_200':reserved/'NE_PAS_OUVRIR_AVANT_GEL_scenarios_reserve_200.csv',
    }
    handlers={};writers={};lhandlers={};lwriters={};mhandlers={};mwriters={};fhandlers={};fwriters={}
    try:
        for split in paths:
            handlers[split]=open(paths[split],'w',newline='',encoding='utf-8')
            writers[split]=csv.writer(handlers[split]);writers[split].writerow(CSV_HEADER)
            lhandlers[split]=open(lbl_paths[split],'w',newline='',encoding='utf-8')
            lwriters[split]=csv.writer(lhandlers[split]);lwriters[split].writerow(['topic_id','label','label_source','evidence_type'])
            mhandlers[split]=open(meta_paths[split],'w',newline='',encoding='utf-8')
            mwriters[split]=csv.writer(mhandlers[split]);mwriters[split].writerow(META_HEADER)
            fhandlers[split]=open(future_paths[split],'w',newline='',encoding='utf-8')
            fwriters[split]=csv.writer(fhandlers[split]);fwriters[split].writerow(['topic_id','country_iso2','period_start','simulated_future_index'])
        topic_counts=Counter();row_counts=Counter();country_series=Counter();zeros=Counter();label_counts=Counter();fams=Counter()
        sample_rows=[]
        for idx,(split,family,label) in enumerate(assignments,1):
            topic=f'syn_m2v4_{idx:06d}'
            is_challenge=(split=='reserve_200')
            n_countries=int(rng.choice([2,3,4,5],p=[.10,.15,.25,.50]))
            countries=sorted(rng.choice(COUNTRIES,size=n_countries,replace=False).tolist())
            if family=='ambig_divergence_pays' and n_countries<2:raise AssertionError('Divergence needs >=2 countries')
            # Ensure opposing behavior by country for divergence with no globally valid label.
            for ci,country in enumerate(countries):
                role='growth' if (ci%2==0) else 'crash'
                latent=base_process(family,rng,challenge=is_challenge,role=role)
                obs=market_values(latent,family,rng,challenge=is_challenge)
                scope=f'SYNTHV1:{topic}:{country}:94M'
                for month,v in zip(MONTHS,obs[:94]):
                    writers[split].writerow([topic,country,month,int(v),scope,GENERATOR_VERSION,
                           '',f'SYNTHETIC_NOT_A_REAL_SEARCH:{topic}',f'SYNTHV1_{split}',
                           'True','SYNTHETIC_GENERATED'])
                for month,v in zip(FUTURE_MONTHS,obs[94:]):
                    fwriters[split].writerow([topic,country,month,int(v)])
                row_counts[split]+=94
                zeros[split]+=int(np.sum(obs[:94]==0))
                country_series[split]+=1
            topic_counts[split]+=1;label_counts[(split,label)]+=1;fams[(split,family)]+=1
            lwriters[split].writerow([topic,label,'PROCESSUS_GENERATEUR_INDEPENDANT_DE_M2','scenario_family_not_model_prediction'])
            mwriters[split].writerow([topic,split,label,family,n_countries,GENERATOR_VERSION,seed,
                  'OOD_COMBINAISONS_PLUS_BRUITEES' if is_challenge else 'REFERENCE_DEVELOPPEMENT',
                  'relative_index_by_topic_country_not_search_volume',
                  'known_generated_process_not_independent_real_world_label','False','False'])
            if family not in [r[1] for r in sample_rows] and split=='developpement_400':
                sample_rows.append((topic,family,label))
    finally:
        for d in (handlers,lhandlers,mhandlers,fhandlers):
            for f in d.values():f.close()
    assert topic_counts==Counter({'developpement_400':400,'reserve_200':200})
    assert sum(row_counts.values())==sum(country_series.values())*94
    assert len(set(MONTHS))==94
    files={str(p.relative_to(out)): {'sha256':digest(p),'bytes':p.stat().st_size}
           for p in sorted(data_dir.rglob('*.csv'))}
    report={
     'dataset':'SILLAGE_M2_V4_SYNTHETIQUE_600_V1', 'generator_version':GENERATOR_VERSION,
     'created_utc':datetime.now(timezone.utc).isoformat(), 'seed':seed, 'n_topics':600,
     'months_per_series':94,'period_start':MONTHS[0],'period_end':MONTHS[-1],
     'markets':list(COUNTRIES), 'n_series':int(sum(country_series.values())),
     'n_observations':int(sum(row_counts.values())),
     'n_future_reserved_rows':int(sum(country_series.values())*12),
     'future_reserved_period':f'{FUTURE_MONTHS[0]} to {FUTURE_MONTHS[-1]}',
     'split_topic_counts':dict(topic_counts), 'split_rows':dict(row_counts),
     'split_country_series':dict(country_series), 'split_zero_rows':dict(zeros),
     'label_counts_by_split':{s:{k:label_counts.get((s,k),0) for k in ('buzz','tendance','indetermine')} for s in paths},
     'scenario_counts':{s:{f:fams.get((s,f),0) for f,_,_,_ in FAMILIES} for s in paths},
     'decision_not_learned_from_m2':True, 'model_or_gt150_used_to_create_labels':False,
     'calibration_with_test_23':False,
     'heldout_challenge':'stronger noise, seasons, late timing, lower contrast, event shocks; independent RNG draws',
     'warning':'Synthetic accuracy != real-world accuracy; synthetic labels reflect generator design only.',
     'files':files,
    }
    (out/'manifest_sha256.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,default=Path(__file__).resolve().parents[1]/'jeu_synthetique_600_v1')
    p.add_argument('--seed',type=int,default=SEED)
    args=p.parse_args()
    print(json.dumps(generate(args.out,args.seed),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
