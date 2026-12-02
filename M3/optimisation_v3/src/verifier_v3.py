#!/usr/bin/env python3
"""Verify shipped V3 pretrained provenance without opening TEST or fitting."""
from pathlib import Path
import hashlib,json,sys
V=Path(__file__).resolve().parents[1]
BASE=V/'pretrained'/'real_train94_oof_v3'
MODEL=BASE/'modele_v3.joblib'
REP=BASE/'rapport_v3.json'

def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()

def main():
 for p in (MODEL,REP):
  if not p.is_file():raise SystemExit(f'MISSING_FILE {p}')
 r=json.loads(REP.read_text(encoding='utf-8'))
 assert r['test_opened'] is False
 assert r['M1_M2_used_as_predictors'] is False
 assert r['model_sha256']==sha(MODEL),(r['model_sha256'],sha(MODEL))
 assert r['source_gt_sha256']=='c52ad6010a4854543a217005af00c1e66829b7e5e776245da76e1fa97d751c13'
 print('V3_PACK_SHA_OK','model_sha256='+sha(MODEL), 'train_topics='+str(r['train_topics_total']), 'test_opened=false')
if __name__=='__main__':main()
