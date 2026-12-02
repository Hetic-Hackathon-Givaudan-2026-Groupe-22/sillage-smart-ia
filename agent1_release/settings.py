"""Configuration of a frozen offline GT150 release. No training here."""
from __future__ import annotations
from dataclasses import dataclass
import os
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
GT_DEFAULT = ROOT/'M2/data/collecte_gt150/GT150_TECH_20261201T115640Z/csv/02_M3_M4_SERIES_94MOIS_TECH_PASS.csv'
M2_DEFAULT = ROOT/'M2/SILLAGE_M2_V4/v43/runs/v43_dev_001/01_models/modele_v43.joblib'
M1_DEFAULT = ROOT/'M2/integration_m1/m1_p0_4_signaux_reels_extrait.csv'
RELEASE=ROOT/'M3/release_final_20261202'
GT_SHA='c52ad6010a4854543a217005af00c1e66829b7e5e776245da76e1fa97d751c13'
M2_SHA='5332338396a67789fabc31125d547060b19f403976eb40aae96f277f85653f04'
V1_SHA='bd9a366d7c7d7019b5d0ee25ba5e7071c0cddb649badc20684b9efd03e4bcf62'
V3_SHA='fd195c540c5f88b601f6e1989f141fb046b6952ba7f04eae9113a1de5e4dbdd9'

@dataclass(frozen=True)
class Settings:
    gt:Path
    m2_model:Path
    m1_events:Path
    v1:Path
    v2:Path
    v2_logistic:Path
    v2_manifest:Path
    v3:Path
    v3_report:Path
    env:str
    api_key:str
    default_as_of:str='2026-10'

    @classmethod
    def from_env(cls):
        def path(key, default):return Path(os.environ.get(key,str(default))).expanduser().resolve()
        return cls(gt=path('SILLAGE_GT_CSV',GT_DEFAULT),
                   m2_model=path('SILLAGE_M2_MODEL',M2_DEFAULT),
                   m1_events=path('SILLAGE_M1_EVENTS',M1_DEFAULT),
                   v1=path('SILLAGE_M3_V1',RELEASE/'frozen_models/cnn_v1_frozen.pt'),
                   v2=path('SILLAGE_M3_V2',RELEASE/'frozen_models/cnn_v2_persistence_frozen.pt'),
                   v2_logistic=path('SILLAGE_M3_V2_LOGISTIC',RELEASE/'frozen_models/v2_logistic_portable_frozen.json'),
                   v2_manifest=path('SILLAGE_M3_V2_MANIFEST',ROOT/'M3/persistance_v2/pretrained/rapport_validation_real.json'),
                   v3=path('SILLAGE_M3_V3',RELEASE/'frozen_models/v3_hgb_frozen.joblib'),
                   v3_report=path('SILLAGE_M3_V3_REPORT',ROOT/'M3/optimisation_v3/pretrained/real_train94_oof_v3/rapport_v3.json'),
                   env=os.environ.get('SILLAGE_ENV','development').lower(),
                   api_key=os.environ.get('SILLAGE_AGENT1_API_KEY',''))

    def paths(self):
        return {k:getattr(self,k) for k in ('gt','m2_model','m1_events','v1','v2','v2_logistic','v2_manifest','v3','v3_report')}
