#!/usr/bin/env python3
"""Controle exhaustif de la base M2: structure, provenance, non-fuite, SHA256."""
import argparse
import json
from collections import Counter
from pathlib import Path
import pandas as pd
import sys

HERE=Path(__file__).resolve().parents[1]
DEFAULT_DATA=HERE/'jeu_synthetique_600_v1'

def test(data:Path):
    sys.path.insert(0,str(HERE))
    from evaluer_m2_v4_synthetique import ensure_original_hash,file_paths
    manifest=ensure_original_hash(data)
    total_topics=set();total_obs=0;total_future=0;totals=[]
    for split,expected in [('developpement',400),('reserve',200)]:
        rawf,labf,metaf,futf=file_paths(split,data)
        raw=pd.read_csv(rawf,encoding='utf-8-sig',low_memory=False)
        labels=pd.read_csv(labf,encoding='utf-8-sig')
        meta=pd.read_csv(metaf,encoding='utf-8-sig')
        future=pd.read_csv(futf,encoding='utf-8-sig')
        topics=set(raw.topic_id);assert len(topics)==expected
        assert len(labels)==expected and labels.topic_id.is_unique
        assert len(meta)==expected and meta.topic_id.is_unique
        assert topics==set(labels.topic_id)==set(meta.topic_id)
        assert total_topics.isdisjoint(topics)
        total_topics.update(topics)
        assert not {'label','expected_label','scenario_family'} & set(raw.columns)
        assert raw.is_synthetic.astype(str).str.lower().eq('true').all()
        assert raw.data_status.eq('SYNTHETIC_GENERATED').all()
        assert raw.value.between(0,100).all()
        assert raw.country_iso2.isin(['FR','US','JP','KR','AE']).all()
        assert raw.period_start.min()=='2019-01-01'
        assert raw.period_start.max()=='2026-10-01'
        assert not raw.duplicated(['topic_id','country_iso2','period_start']).any()
        sizes=raw.groupby(['topic_id','country_iso2']).size()
        assert sizes.eq(94).all()
        assert future.topic_id.isin(topics).all()
        assert future.period_start.min()=='2026-11-01'
        assert future.period_start.max()=='2027-10-01'
        futsizes=future.groupby(['topic_id','country_iso2']).size()
        assert futsizes.eq(12).all()
        assert sizes.index.equals(futsizes.index)
        assert labels.label.isin(['buzz','tendance','indetermine']).all()
        assert not meta.eligible_for_real_world_accuracy.astype(str).str.lower().eq('true').any()
        truth=meta.set_index('topic_id').expected_label
        assert labels.set_index('topic_id').label.equals(truth)
        total_obs+=len(raw);total_future+=len(future)
        counts=labels.label.value_counts().to_dict()
        totals.append({'split':split,'topics':len(topics),'series':len(sizes),
                       'observations':len(raw),'hidden_future_rows':len(future),
                       'label_counts':counts,'n_zeros':int(raw.value.eq(0).sum())})
    assert total_obs==manifest['n_observations']==240828
    assert total_future==manifest['n_future_reserved_rows']==30744
    assert len(total_topics)==manifest['n_topics']==600
    summary={'status':'QUALITY_CHECKS_PASSED','dataset':str(data),'topics':len(total_topics),
             'observations':total_obs,'future_reserved':total_future,'splits':totals,
             'checks':['sha256_tous_fichiers','aucun_topic_commun','94_mois_par_serie',
                       '12_mois_futurs_separes','indices_0_100','aucun_label_dans_X',
                       'aucune_donnee_reelle','coverage_pays','labels_consistants']}
    return summary

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--data',type=Path,default=DEFAULT_DATA)
    args=parser.parse_args()
    print(json.dumps(test(args.data),ensure_ascii=False,indent=2))
