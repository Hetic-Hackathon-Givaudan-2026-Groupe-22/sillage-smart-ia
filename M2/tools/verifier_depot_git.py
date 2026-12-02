#!/usr/bin/env python3
"""Refuser les fichiers prives M2 stagés dans l'index Git; ne modifie rien."""
from pathlib import Path
import subprocess,sys,json
ROOT=Path(__file__).resolve().parents[1]

def main():
 repo=subprocess.run(['git','rev-parse','--show-toplevel'],cwd=ROOT,text=True,capture_output=True)
 if repo.returncode:
  print('PAS_ENCORE_UN_CLONE_GIT : verifier uniquement apres extraction dans sillage-ia')
  return
 r=Path(repo.stdout.strip()).resolve()
 files=subprocess.run(['git','ls-files','--cached','--full-name'],cwd=ROOT,text=True,capture_output=True,check=True).stdout.splitlines()
 block=[]
 for full in files:
  p=Path(full).as_posix()
  if not p.startswith('M2/'):continue
  lower=p.lower()
  if (lower.endswith(('.joblib','.pkl','.env')) or
      '/data/gt150_v32_fige/' in lower or
      '/data/collecte_gt150/' in lower or
      '/v43/runs/' in lower or
      '/v42/augmentation_indetermine/datasets/' in lower or
      '/jeu_synthetique_600_v1/data/' in lower or
      '/archives_privees/' in lower or
      '/prive_modele_v43/' in lower):
   block.append(p)
 if block:
  print(json.dumps({'status':'REFUS_PUBLICATION_DONNEES_PRIVEES','fichiers_interdits':block},ensure_ascii=False,indent=2))
  raise SystemExit(2)
 print(json.dumps({'status':'INDEX_GIT_M2_SANS_DONNEES_REELLES','tracked_M2_files':sum(f.startswith('M2/') for f in files)},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
