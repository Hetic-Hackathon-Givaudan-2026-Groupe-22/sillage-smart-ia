#!/usr/bin/env python3
"""Conserver la vraie release GT150 collectee/nettoyee techniquement dans M2, sans ecraser.

Inspecter avant copier. N'inclut aucun modele; ne retransforme/renormalise pas les indices.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, shutil
from pathlib import Path

ALLOWED={'.csv','.tsv','.json','.md','.txt'}
REFERENCE=Path('csv/02_M3_M4_SERIES_94MOIS_TECH_PASS.csv')
EXPECTED_ROWS=59784
EXPECTED_TOPICS=147
MAX_FILES=300
MAX_TOTAL_BYTES=500*1024*1024

def sha(p:Path):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
 return h.hexdigest()

def check_main(p:Path):
 if not p.is_file():raise FileNotFoundError('CSV techniquement nettoye GT150 manquant : '+str(p))
 # CSV conserve son schema. Ne pas resynthesiser les donnnees.
 with p.open('r',encoding='utf-8-sig',newline='') as f:
  reader=csv.DictReader(f)
  required={'topic_id','country_iso2','period_start','value','is_synthetic','data_status'}
  if not required<=set(reader.fieldnames or []):raise RuntimeError('Colonnes non conformes dans '+str(p))
  n=0;topics=set();countries=set();bad=0;keys=set();duplicate=0
  for row in reader:
   n+=1;topics.add(row['topic_id']);countries.add(row['country_iso2'])
   if str(row['is_synthetic']).strip().lower() not in ('false','0') or row['data_status']!='TECHNICAL_PASS_NOT_BUSINESS_VALIDATED':bad+=1
   key=(row['topic_id'],row['country_iso2'],row['period_start'])
   if key in keys:duplicate+=1
   keys.add(key)
   try:
    val=float(row['value'])
    if not 0<=val<=100:bad+=1
   except ValueError:bad+=1
 if (n,len(topics),bad,duplicate)!=(EXPECTED_ROWS,EXPECTED_TOPICS,0,0):
  raise RuntimeError(f'Source differe du GT150 technique : lignes={n}, topics={len(topics)}, invalides={bad}, doublons={duplicate}')
 return {'n_rows':n,'n_topics':len(topics),'countries':sorted(countries),'sha256':sha(p),'label_status':'TECH_PASS_NON_VALIDE_METIER'}

def main():
 a=argparse.ArgumentParser(description=__doc__)
 sp=a.add_subparsers(dest='operation',required=True)
 for verb in ('inspect','copy'):
  p=sp.add_parser(verb)
  p.add_argument('--source-release',type=Path,required=True)
  if verb=='copy':p.add_argument('--destination',type=Path,required=True)
 args=a.parse_args()
 source=args.source_release.resolve(strict=True)
 if not source.is_dir():raise RuntimeError('Attendu un dossier de release TECH GT150')
 summary=check_main(source/REFERENCE)
 files=[]; total=0
 for p in sorted(source.rglob('*')):
  if p.is_symlink():raise RuntimeError('Liens symboliques refuses dans la source: '+str(p))
  if not p.is_file() or p.suffix.lower() not in ALLOWED:continue
  rel=p.relative_to(source)
  if any(part.startswith('.') for part in rel.parts):continue
  files.append(p);total+=p.stat().st_size
 if len(files)>MAX_FILES or total>MAX_TOTAL_BYTES:raise RuntimeError(f'Release trop grande : {len(files)} fichiers, {total} octets. Trier manuellement avant partage.')
 manifest={p.relative_to(source).as_posix():sha(p) for p in files}
 out={'status':'GT150_TECH_INSPECTE_SANS_TRANSFORMATION','source':str(source),'main_csv':summary,'n_files':len(files),'total_bytes':total,'files_sha256':manifest}
 if args.operation=='copy':
  dest=args.destination.resolve()
  if source==dest or source in dest.parents or dest in source.parents:
   raise RuntimeError('Destination doit etre distincte de la source')
  if dest.exists():raise FileExistsError('Refus ecrasement: '+str(dest))
  dest.mkdir(parents=True,exist_ok=False)
  for p in files:
   target=dest/p.relative_to(source)
   target.parent.mkdir(parents=True,exist_ok=True)
   with p.open('rb') as src, target.open('xb') as dst:shutil.copyfileobj(src,dst)
   if sha(p)!=sha(target):raise RuntimeError('Copie differente: '+str(target))
  (dest/'MANIFEST_COPIE_SOURCE_SHA256.json').write_text(json.dumps({'status':'COPY_OF_TECH_RELEASE_NOT_BUSINESS_VALIDATED','source':str(source),'n_files':len(files),'sha256':manifest},ensure_ascii=False,indent=2),encoding='utf-8')
  out={'status':'GT150_TECH_COPIE_CONFORME_SANS_ECRASEMENT','destination':str(dest),'n_files':len(files),'original_main_csv_sha256':summary['sha256']}
 print(json.dumps(out,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
