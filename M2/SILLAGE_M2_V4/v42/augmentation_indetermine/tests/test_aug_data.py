#!/usr/bin/env python3
"""Contrôles non destructifs de l'ajout TRAIN (réserve 200 jamais ouverte)."""
from pathlib import Path
import sys
import json
import pandas as pd

HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE))
import run_augmentation as aug


def main():
    ds=HERE/'datasets'/'train_ambig_futur_v1'
    manifest=json.loads((ds/'manifest_aug_train.json').read_text(encoding='utf-8'))
    paths={
      'new_observations':ds/'synthetic_ambiguities_train_only.csv',
      'labels':ds/'labels_ambiguite_train_only.csv',
      'futures':ds/'futurs_contrefactuels_AUDIT_SEULEMENT.csv',
      'combined':ds/'VUE_TRAIN_REEL_94_PLUS_SYNTH_32.csv',
    }
    for key,p in paths.items():
        assert aug.sha256(p)==manifest['hashes_new_files'][key],key
    new=pd.read_csv(paths['new_observations'])
    lab=pd.read_csv(paths['labels'])
    future=pd.read_csv(paths['futures'])
    combo=pd.read_csv(paths['combined'],low_memory=False)
    assert (len(new),new.topic_id.nunique())==(12032,32)
    assert (len(combo),combo.topic_id.nunique())==(50102,126)
    assert combo['dataset_role'].eq('TRAIN_REAL_94_UNCHANGED').sum()==38070
    assert combo['dataset_role'].eq('TRAIN_SYNTH_AMBIGUITY_ADDITIONAL').sum()==12032
    assert not {'label','reference_label'} & set(combo.columns)
    assert lab.label.eq('indetermine').all()
    assert len(future)==32*4*12*2
    assert set(future.future_branch)=={'chute','maintien'}
    assert future.groupby(['topic_id','country_iso2','future_branch']).size().eq(12).all()
    assert not set(new.topic_id) & set(aug.v41.legacy.read_split('train',with_labels=False)[0].topic_id)
    # Validation historique et TEST: seules les colonnes identifiants sont lues.
    paths_old=aug.v41.legacy.COPIED_ARCHIVE
    orig_ids=[]
    for name in ('test','validation'):
        q=paths_old/aug.v41.legacy.SPLITS[name]
        orig_ids.extend(pd.read_csv(q,usecols=['topic_id']).topic_id.unique().tolist())
    assert not set(new.topic_id) & set(orig_ids)
    assert aug.FAMILY not in aug.checks_old_families()
    for t,g in new.groupby('topic_id'):
        assert g.country_iso2.nunique()==4
        assert g.groupby('country_iso2').size().eq(94).all()
    assert manifest['fraction_real_rows_in_combined']>.75
    print('AUGMENTATION_TRAIN_OK : 94 reels conserves + 32 ambiguites distinctes, 75.99% lignes reelles; TEST/VALIDATION inchanges; reserve non lue')
if __name__=='__main__':main()
