#!/usr/bin/env python3
"""Sauv. privée du projet: écrit une archive ZIP hors Git contenant data/synthetic/runs, sans écrasement."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import argparse,hashlib,json
ROOT=Path(__file__).resolve().parents[1]
PRIVATE=[ROOT/'data/collecte_gt150', ROOT/'SILLAGE_M2_V4/data', ROOT/'SILLAGE_M2_V4/validation_synthetique/jeu_synthetique_600_v1/data',
         ROOT/'SILLAGE_M2_V4/v42/augmentation_indetermine/datasets', ROOT/'SILLAGE_M2_V4/v43/runs']

def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--out',required=True,type=Path);args=ap.parse_args()
 dest=args.out.resolve();dest.parent.mkdir(parents=True,exist_ok=True)
 if dest.exists():raise FileExistsError('Refus écrasement : '+str(dest))
 paths=[p for d in PRIVATE if d.exists() for p in d.rglob('*') if p.is_file() and not p.is_symlink() and '__pycache__' not in p.parts]
 if not paths:raise FileNotFoundError('Aucune donnée locale privée à archiver : faire collecter_artefacts_locaux.py')
 hashes={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
 with ZipFile(dest,'x',ZIP_DEFLATED,compresslevel=6) as z:
  for p in paths:z.write(p,p.relative_to(ROOT).as_posix())
  z.writestr('INVENTAIRE_SHA256_PRIVE.json',json.dumps({'files_sha256':hashes},ensure_ascii=False,indent=2))
 print(json.dumps({'status':'ARCHIVE_PRIVEE_CREEE_A_NE_PAS_PUBLIER','zip':str(dest),'n_files':len(paths)},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
