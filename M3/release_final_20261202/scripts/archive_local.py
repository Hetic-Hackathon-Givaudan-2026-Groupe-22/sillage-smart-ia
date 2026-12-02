"""Complete local scientific archive safely from exact frozen originals. No overwrites.

Usage: py -3.12 M3/release_final_20261202/scripts/archive_local.py [--archive-raw-local]
"""
from pathlib import Path
import hashlib, json, shutil, argparse

SCRIPT=Path(__file__).resolve()
REL=SCRIPT.parents[1]
ROOT=SCRIPT.parents[3]
TARGETS={
 'gt150': (ROOT/'M2/data/collecte_gt150/GT150_TECH_20261201T115640Z/csv/02_M3_M4_SERIES_94MOIS_TECH_PASS.csv',
          'c52ad6010a4854543a217005af00c1e66829b7e5e776245da76e1fa97d751c13'),
 'split_index': (ROOT/'M2/SILLAGE_M2_V4/data/GT150_V32_FIGE/01_BASE_MAITRE/INDEX_147_CONCEPTS_SPLITS_LABELS.csv',
          '4c4145f04b22d9fb24b9f94e1df00ba85835c92105d023c5fc4095b174deb718'),
 'freeze': (ROOT/'M3/test23_final/runs/freeze_001/freeze.json',
          'a9d42c8f84960a32541a6f984d6744511c58b2389e67929dde400313175cb534'),
 'predictions': (REL/'outputs_test23/predictions_blind.csv',
          '34c0839589dac1844cc489db2f1ad73c8b6098315301e1184153ec0d4ef8f524'),
 'v1': (ROOT/'M3/runs/cnn_w24_v1/cnn1d_multihorizon_w24_state_dict.pt',
          'bd9a366d7c7d7019b5d0ee25ba5e7071c0cddb649badc20684b9efd03e4bcf62'),
 'v2': (ROOT/'M3/persistance_v2/pretrained/modele_persistence_6m_cnn_v2_state_dict.pt',
          'd4e635542997ed62359f230e7777f55ff4f5510a374b91bd42f99e93f5d2d721'),
 'v3': (ROOT/'M3/optimisation_v3/pretrained/real_train94_oof_v3/modele_v3.joblib',
          'fd195c540c5f88b601f6e1989f141fb046b6952ba7f04eae9113a1de5e4dbdd9')
}

def sha256(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
 return h.hexdigest()

def main():
 p=argparse.ArgumentParser();p.add_argument('--archive-raw-local',action='store_true');args=p.parse_args()
 audit={}
 for key,(path,expected) in TARGETS.items():
  if not path.is_file():raise SystemExit(f'STOP missing {key}: {path}')
  digest=sha256(path)
  if digest!=expected:raise SystemExit(f'STOP SHA mismatch {key}: {digest}')
  audit[key]={'repository_path':str(path.relative_to(ROOT)), 'sha256':digest,'verified':True}
 proofs=REL/'proofs';proofs.mkdir(parents=True,exist_ok=True)
 dst=proofs/'freeze_001_verified.json'
 if dst.exists() and sha256(dst)!=TARGETS['freeze'][1]:raise SystemExit('STOP frozen proof differs')
 if not dst.exists():shutil.copy2(TARGETS['freeze'][0],dst)
 # This file was missing in the model-side artifact upload; do not fabricate it.
 pre=ROOT/'M3/test23_final/runs/preflight_fix001/preflight.json'
 if pre.is_file():
  dst=proofs/'preflight_fix001_original.json'
  if not dst.exists(): shutil.copy2(pre,dst)
  audit['preflight']={'sha256':sha256(pre),'verified_copy':True}
 if args.archive_raw_local:
  raw=REL/'private_raw';raw.mkdir(exist_ok=True)
  for key in ('gt150','split_index'):
   src=TARGETS[key][0];dst=raw/src.name
   if dst.exists() and sha256(dst)!=TARGETS[key][1]:raise SystemExit('STOP raw copy differs')
   if not dst.exists():shutil.copy2(src,dst)
   audit[key]['copied_local_only']=True
 report=proofs/'LOCAL_PROVENANCE_VALIDATED.json'
 if report.exists():
  raise SystemExit('STOP local attestation already exists; archive is immutable')
 report.write_text(json.dumps({'status':'LOCAL_SCIENTIFIC_ARCHIVE_COMPLETE',
  'test23_is_consumed':True,'commercial_decision_human_only':True,
  'raw_copies_git_ignored':args.archive_raw_local,'verified_files':audit},
  indent=2,ensure_ascii=False),encoding='utf-8')
 print(json.dumps({'status':'LOCAL_SCIENTIFIC_ARCHIVE_COMPLETE',
     'freeze_proof_written':True,'source_hashes_verified':len(TARGETS),
     'test23_is_consumed':True,'raw_copied_locally':args.archive_raw_local},indent=2))

if __name__=='__main__':main()
