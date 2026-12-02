#!/usr/bin/env python3
"""Collecter les VRAIES données GT150 et le vrai modèle V4.3 du PC local.

Aucun accès réseau. Refuse les données de démonstration. Pas d'écrasement.
"""
from __future__ import annotations
import argparse, hashlib, json, shutil
from pathlib import Path
import pandas as pd

EXPECTED={'TRAIN_94_CONCEPTS_SANS_LABEL.csv':(94,38070),
          'TEST_23_CONCEPTS_SANS_LABEL.csv':(23,10058),
          'VALIDATION_30_CONCEPTS_LABELS_HISTORIQUES.csv':(30,11656)}
MODEL_HASH='5332338396a67789fabc31125d547060b19f403976eb40aae96f277f85653f04'
BLOCKED_PREFIXES=('demo_','train_test_syn_','syn_m2v4_','mock_','test_')

def sha(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
 return h.hexdigest()

def source_check(src:Path):
 src=src.resolve(strict=True)
 root=src/'data/GT150_V32_FIGE'
 manifest_path=root/'03_AUDIT/MANIFEST_SHA256.json'
 if not manifest_path.is_file():raise RuntimeError('Manifeste V3.2/V4 officiel absent : '+str(manifest_path))
 m=json.loads(manifest_path.read_text(encoding='utf-8-sig'))
 hashes=m.get('files_sha256')
 if not isinstance(hashes,dict) or not hashes: raise RuntimeError('Manifeste sans files_sha256')
 for name,expected in hashes.items():
  rel=Path(name.replace('\\','/'))
  if rel.is_absolute() or '..' in rel.parts:raise RuntimeError('Chemin manifest non sûr : '+name)
  file=root/rel
  if file.is_symlink() or not file.is_file() or sha(file)!=expected:
   raise RuntimeError('Source modifiée/manquante : '+str(file))
 meta={};groups={}
 for name,(expected_n,expected_rows) in EXPECTED.items():
  file=root/'02_SPLITS'/name
  if not file.is_file():raise FileNotFoundError(file)
  d=pd.read_csv(file,encoding='utf-8-sig',low_memory=False)
  req={'topic_id','country_iso2','period_start','value','split'}
  if not req.issubset(d.columns): raise RuntimeError('Schéma GT150 incompatible : '+name)
  n=d.topic_id.nunique()
  if (n,len(d))!=(expected_n,expected_rows):
   raise RuntimeError(f'{name}: n topics/rows {n}/{len(d)} inattendu (attendu {expected_n}/{expected_rows})')
  ids=set(d.topic_id.astype(str).str.strip())
  if any(k.lower().startswith(BLOCKED_PREFIXES) for k in ids):
   raise RuntimeError(f'{name}: identifiants de données fictives ou synthétiques détectés : copie refusée')
  if 'is_synthetic' in d.columns and d.is_synthetic.astype(str).str.lower().isin(('true','1')).any():
   raise RuntimeError(f'{name}: valeurs synthétiques marquées is_synthetic=True')
  if not d['value'].between(0,100).all():raise RuntimeError('Indice hors 0-100 : '+name)
  if d[['topic_id','country_iso2','period_start']].duplicated().any():raise RuntimeError('Doublons : '+name)
  groups[name]=ids
  meta[name]={'topics':n,'observations':len(d),'sha256':sha(file)}
 if any(groups[a]&groups[b] for a,b in [('TRAIN_94_CONCEPTS_SANS_LABEL.csv','TEST_23_CONCEPTS_SANS_LABEL.csv'),('TRAIN_94_CONCEPTS_SANS_LABEL.csv','VALIDATION_30_CONCEPTS_LABELS_HISTORIQUES.csv'),('TEST_23_CONCEPTS_SANS_LABEL.csv','VALIDATION_30_CONCEPTS_LABELS_HISTORIQUES.csv')]):
  raise RuntimeError('Fuite entre les 3 partitions')
 real_model=src/'v43/runs/v43_dev_001/01_models/modele_v43.joblib'
 model_state={'present':real_model.is_file(),'expected_sha256':MODEL_HASH,'sha256':sha(real_model) if real_model.is_file() else None}
 if real_model.is_file() and model_state['sha256']!=MODEL_HASH:
  raise RuntimeError('Modèle V4.3 trouvé MAIS SHA différent. Ne pas substituer de faux poids !')
 return root,manifest_path,hashes,meta,real_model,model_state

def copy_immutable(src:Path,dest:Path):
 if src.is_symlink() or not src.is_file():raise RuntimeError('Fichier lien/absent refusé : '+str(src))
 if dest.exists():
  if dest.is_file() and sha(dest)==sha(src):return 'identique_deja_present'
  raise FileExistsError('Refus écrasement : '+str(dest))
 dest.parent.mkdir(parents=True,exist_ok=True)
 with src.open('rb') as f, dest.open('xb') as g: shutil.copyfileobj(f,g)
 if sha(dest)!=sha(src):raise RuntimeError('Copie corrompue : '+str(dest))
 return 'copie'

def command():
 ap=argparse.ArgumentParser(description=__doc__)
 sp=ap.add_subparsers(dest='operation',required=True)
 for verb in ('inspect','copy'):
  p=sp.add_parser(verb);p.add_argument('--source',required=True,type=Path)
  if verb=='copy':p.add_argument('--destination',required=True,type=Path)
 args=ap.parse_args()
 root,manifest,hashes,meta,model,model_state=source_check(args.source)
 out={'status':'ARCHIVE_GT150_VERIFIEE_SANS_DEMO', 'source':str(args.source),'splits':meta,'manifest_sha256':sha(manifest),
      'files_manifest_count':len(hashes),'model':model_state}
 if args.operation=='copy':
  dest=args.destination.resolve()
  if dest==args.source.resolve() or str(dest).startswith(str(args.source.resolve())+'/'):
   raise RuntimeError('Destination doit être une NOUVELLE release, pas dossier historique')
  n=0
  for relative in hashes:
   rel=Path(relative.replace('\\','/'))
   copy_immutable(root/rel,dest/'data/GT150_V32_FIGE'/rel);n+=1
  copy_immutable(manifest,dest/'data/GT150_V32_FIGE/03_AUDIT/MANIFEST_SHA256.json')
  out['copied_archive_files']=n
  # archiver tout le run original si disponible, mais ne rien commit sur Git
  original_run=args.source.resolve()/'v43/runs/v43_dev_001'
  if original_run.is_dir():
   for s in original_run.rglob('*'):
    if s.is_file() and not s.is_symlink():
     copy_immutable(s,dest/'v43/runs/v43_dev_001'/s.relative_to(original_run))
   out['original_run_archived']=True
  else:out['original_run_archived']=False
  out['warning']='REPERTOIRES data/ et runs/ PRIVES : NE PAS COMMITTER SUR GITHUB PUBLIC.'
 print(json.dumps(out,ensure_ascii=False,indent=2))

if __name__=='__main__':command()
