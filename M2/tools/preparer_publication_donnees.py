#!/usr/bin/env python3
"""Préparer la publication volontaire et vérifiée des données M2 dans un dépôt public.

Usage, depuis la racine sillage-ia :
  py -3.12 M2/tools/preparer_publication_donnees.py prepare
  py -3.12 M2/tools/preparer_publication_donnees.py inspect
  py -3.12 M2/tools/preparer_publication_donnees.py stage --confirm-public

Aucun push ou commit automatique. Respecte les fichiers existants, sans les écraser.
La vérification cryptographique n'implique PAS l'autorisation juridique de diffusion.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, shutil, subprocess, sys, zipfile
from datetime import datetime, timezone
from pathlib import Path

HERE=Path(__file__).resolve().parent
M2=HERE.parent
REPO=M2.parent
SOURCE=REPO.parent/'SILLAGE_M2_V4'
GT_SOURCE=REPO.parent/'SILLAGE_GT150_TECH_RELEASES'/'GT150_TECH_20261201T115640Z'
GT_TARGET=M2/'data'/'collecte_gt150'/'GT150_TECH_20261201T115640Z'
BASE=M2/'SILLAGE_M2_V4'
SYN_REL=Path('validation_synthetique/jeu_synthetique_600_v1')
AUG_REL=Path('v42/augmentation_indetermine/datasets/train_ambig_futur_v1')
TRAIN_SHA={
 'TRAIN_94_CONCEPTS_SANS_LABEL.csv':'23b7d13925ceea7ba3adab731c0513ff25f2a60c127ae8c220179cb1b64d73e5',
 'TEST_23_CONCEPTS_SANS_LABEL.csv':'c09b3011493442ab98c08fa613010a7fd76adbb7c07cf82903d36290f77c8778',
 'VALIDATION_30_CONCEPTS_LABELS_HISTORIQUES.csv':'2b61a2ba48a4f91887caed00445946df4943ea4afed8b9cf4bf3ba56f265cfe7'}
GT_SHA='c52ad6010a4854543a217005af00c1e66829b7e5e776245da76e1fa97d751c13'
MODEL_SHA='5332338396a67789fabc31125d547060b19f403976eb40aae96f277f85653f04'
DATA_REL=[
 'M2/SILLAGE_M2_V4/data/GT150_V32_FIGE',
 'M2/data/collecte_gt150/GT150_TECH_20261201T115640Z',
 'M2/SILLAGE_M2_V4/validation_synthetique/jeu_synthetique_600_v1/data',
 'M2/SILLAGE_M2_V4/v42/augmentation_indetermine/datasets/train_ambig_futur_v1',
 'M2/SILLAGE_M2_V4/v43/runs/v43_dev_001',
]
SYN_REQUIRED=[
 'data/developpement_400/FUTUR_SIMULE_12M_developpement.csv',
 'data/developpement_400/labels_developpement_400.csv',
 'data/developpement_400/scenarios_developpement_400.csv',
 'data/developpement_400/series_m2_developpement_400.csv',
 'data/reserve_200/NE_PAS_OUVRIR_AVANT_GEL_futur_simule_12M_reserve.csv',
 'data/reserve_200/NE_PAS_OUVRIR_AVANT_GEL_labels_reserve_200.csv',
 'data/reserve_200/NE_PAS_OUVRIR_AVANT_GEL_scenarios_reserve_200.csv',
 'data/reserve_200/series_m2_reserve_200.csv',
]
ALLOWED_EXT={'.csv','.tsv','.json','.md','.txt','.joblib','.png','.pdf','.html','.tex'}
BLOCKED_NAMES=('secret','password','credential','private_key','access_token','.env')

def sha(path:Path)->str:
 h=hashlib.sha256()
 with path.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
 return h.hexdigest()

def assert_expected(path:Path,expected:str,label:str):
 if not path.is_file() or path.is_symlink():raise RuntimeError(f'{label} absent : {path}')
 observed=sha(path)
 if observed!=expected:raise RuntimeError(f'{label} SHA-256 incorrect : {observed}; attendu {expected}')
 return {'path':str(path.relative_to(REPO)),'sha256':observed,'bytes':path.stat().st_size}

def safe_relative(rel):
 p=Path(str(rel).replace('\\','/'))
 if p.is_absolute() or '..' in p.parts:raise RuntimeError('Chemin manifest suspect : '+str(rel))
 return p

def copy_immutable(src:Path,dst:Path):
 if src.is_symlink() or not src.is_file():raise RuntimeError('Source absente/lien symbolique : '+str(src))
 if dst.exists():
  if dst.is_file() and sha(dst)==sha(src):return
  raise RuntimeError('Refus ecrasement, fichiers differents : '+str(dst))
 dst.parent.mkdir(parents=True,exist_ok=True)
 with src.open('rb') as f,dst.open('xb') as g: shutil.copyfileobj(f,g)
 if sha(dst)!=sha(src):raise RuntimeError('Echec verification de copie : '+str(dst))

def copy_folder(src:Path,dst:Path):
 if not src.is_dir():raise RuntimeError('Dossier source manquant : '+str(src))
 n=0
 for p in src.rglob('*'):
  if p.is_symlink():raise RuntimeError('Lien symbolique interdit : '+str(p))
  if p.is_file():
   if any(x in p.name.lower() for x in BLOCKED_NAMES):raise RuntimeError('Fichier potentiellement sensible : '+str(p))
   copy_immutable(p,dst/p.relative_to(src)); n+=1
 return n

def from_synthetic_zip():
 name='SILLAGE_M2_V43_DONNEES_SYNTHETIQUES_600.zip'
 candidates=[REPO.parent/name, Path.home()/'Downloads'/name]
 found=next((x for x in candidates if x.is_file()),None)
 if not found: raise RuntimeError('600 donnees synthetiques manquantes : copier le dossier data/ depuis ton ancien SILLAGE_M2_V4, ou placer '+name+' dans Downloads')
 prefix='SILLAGE_M2_V4/validation_synthetique/jeu_synthetique_600_v1/'
 n=0
 with zipfile.ZipFile(found) as z:
  for info in z.infolist():
   if not info.filename.startswith(prefix+'data/') or info.is_dir():continue
   tail=safe_relative(info.filename[len(prefix):]);dest=BASE/SYN_REL/tail
   if dest.exists():
    with z.open(info) as s: b=s.read()
    if hashlib.sha256(b).hexdigest()!=sha(dest):raise RuntimeError('ZIP differe du fichier existant : '+str(dest))
   else:
    dest.parent.mkdir(parents=True,exist_ok=True)
    with z.open(info) as src, dest.open('xb') as dst:shutil.copyfileobj(src,dst)
   n+=1
 if n!=8:raise RuntimeError(f'Archive synth incomplet : {n}/8 fichiers')
 return n

def prepare():
 if not SOURCE.is_dir():raise RuntimeError('Ancien dossier M2 absent : '+str(SOURCE))
 partitions=BASE/'data/GT150_V32_FIGE/02_SPLITS'
 if not all((partitions/x).is_file() for x in TRAIN_SHA):
  subprocess.run([sys.executable,str(HERE/'collecter_artefacts_locaux.py'),'copy','--source',str(SOURCE),'--destination',str(BASE)],check=True)
 if not GT_TARGET.is_dir():
  subprocess.run([sys.executable,str(HERE/'copier_collecte_gt150.py'),'copy','--source-release',str(GT_SOURCE),'--destination',str(GT_TARGET)],check=True)
 synth=BASE/SYN_REL/'data'
 if not all((BASE/SYN_REL/p).is_file() for p in SYN_REQUIRED):
  old=SOURCE/SYN_REL/'data'
  if old.is_dir(): copy_folder(old,synth)
  else:from_synthetic_zip()
 if not (BASE/AUG_REL/'manifest_aug_train.json').is_file():
  copy_folder(SOURCE/AUG_REL,BASE/AUG_REL)
 print('PREPARATION_TERMINEE : copies sans ecrasement; verifier avec inspect avant stage')

def inspect():
 checked={}
 split_dir=BASE/'data/GT150_V32_FIGE/02_SPLITS'
 for name,expected in TRAIN_SHA.items():checked[name]=assert_expected(split_dir/name,expected,name)
 checked['gt150_clean']=assert_expected(GT_TARGET/'csv/02_M3_M4_SERIES_94MOIS_TECH_PASS.csv',GT_SHA,'GT150 nettoye')
 checked['modele_v43']=assert_expected(BASE/'v43/runs/v43_dev_001/01_models/modele_v43.joblib',MODEL_SHA,'modele V43')
 main_manifest=GT_TARGET/'MANIFEST_COPIE_SOURCE_SHA256.json'
 if not main_manifest.is_file():raise RuntimeError('Manifeste source GT150 absent : '+str(main_manifest))
 mf=json.loads(main_manifest.read_text(encoding='utf-8-sig'))
 if len(mf.get('sha256',{}))!=9:raise RuntimeError('GT150 collecte incomplet : manifeste != 9 fichiers')
 for name,expected in mf['sha256'].items():
  rel=safe_relative(name)
  checked['source/'+name]=assert_expected(GT_TARGET/rel,expected,'collecte '+name)
 synthroot=BASE/SYN_REL
 sm=synthroot/'manifest_sha256.json'
 if not sm.is_file():raise RuntimeError('Manifeste synth 600 absent')
 synth=json.loads(sm.read_text(encoding='utf-8-sig'))
 if synth.get('n_topics')!=600 or synth.get('split_topic_counts')!={'developpement_400':400,'reserve_200':200}:
  raise RuntimeError('Manifest synth != 600 (400+200)')
 for rel in SYN_REQUIRED:
  filedata=synth.get('files',{}).get(rel,{})
  if not filedata.get('sha256'):raise RuntimeError('Hash synth manque : '+rel)
  checked['synthetique/'+rel]=assert_expected(synthroot/rel,filedata['sha256'],'synth '+rel)
 aug=BASE/AUG_REL
 ap=aug/'manifest_aug_train.json'
 if not ap.is_file():raise RuntimeError('32 ambiguites preparees absentes : '+str(ap))
 am=json.loads(ap.read_text(encoding='utf-8-sig'))
 if am.get('new_synthetic_ambiguous_topics')!=32 or am.get('new_synthetic_rows')!=12032:
  raise RuntimeError('Augmentation synth != 32 concepts/12032 lignes')
 if am.get('original_real_train_sha256')!=TRAIN_SHA['TRAIN_94_CONCEPTS_SANS_LABEL.csv']:
  raise RuntimeError('Augmentation liee a un TRAIN different')
 for k,f in {'new_observations':'synthetic_ambiguities_train_only.csv','labels':'labels_ambiguite_train_only.csv','futures':'futurs_contrefactuels_AUDIT_SEULEMENT.csv','combined':'VUE_TRAIN_REEL_94_PLUS_SYNTH_32.csv'}.items():
  checked['augmentation/'+f]=assert_expected(aug/f,am['hashes_new_files'][k],'augmentation '+f)
 roots=[REPO/x for x in DATA_REL]
 bad=[];n=0;total=0;large=[]
 for d in roots:
  if not d.is_dir():raise RuntimeError('Repertoire à publier manquant : '+str(d))
  for p in d.rglob('*'):
   if p.is_symlink():bad.append(str(p));continue
   if not p.is_file():continue
   n+=1;size=p.stat().st_size;total+=size
   if size>95*1024*1024:bad.append('GitHub refuse >95 MiB : '+str(p))
   elif size>50*1024*1024:large.append({'file':str(p.relative_to(REPO)),'bytes':size})
   if p.suffix.lower() not in ALLOWED_EXT or any(x in p.name.lower() for x in BLOCKED_NAMES):bad.append('Nom ou extension à contrôler : '+str(p))
 if bad:raise RuntimeError('Publication BLOQUEE; fichier(s) à vérifier : '+json.dumps(bad,ensure_ascii=False))
 out={'status':'PRÊT_POUR_DECISION_DE_PUBLICATION_PUBLIQUE','n_ensembles':len(roots),'n_files':n,'total_bytes':total,'files_gt150':9,'splits':94+23+30,'synth_dev':400,'synth_reserve_deja_consomme':200,'augment_ambigue':32,'modele_hash':MODEL_SHA,'files_over_50MiB':large,'checked_critical_files':len(checked),'warning':'Empreinte valide != droit de rediffusion. Contrôler les droits de source et les secrets avant publication.'}
 print(json.dumps(out,ensure_ascii=False,indent=2))
 return out,checked

def stage(confirm_public:bool):
 if not confirm_public:raise RuntimeError('Publication publique: passer --confirm-public si les droits de redistribution ont été vérifiés')
 result,checked=inspect()
 manifest={'notice':'Publication volontaire de GT150 / scenarios synth / poids M2 V4.3 dans un dépôt public',
  'status':'REPRODUCIBILITE_TECHNIQUE_N_EST_PAS_VALIDATION_METIER',
  'created_utc':datetime.now(timezone.utc).isoformat(),
  'origin':'Google Trends (https://trends.google.com/), GT150 et assemblage G22; indices normalisés 0-100, pas des volumes de ventes',
  'legal':'La présence dans GitHub ne crée pas de licence de rediffusion; vérification de droits sous responsabilité du propriétaire du jeu',
  'test_independance':'Le test synthétique 200 est déjà consommé; performance TEST réel non calculable sans labels métier indépendants',
  'critical_hashes':{k:v['sha256'] for k,v in checked.items()},
  'counts':result}
 note=M2/'docs/STATUT_PUBLICATION_DONNEES_GT150.md'
 note.write_text(f"""# Publication du jeu M2 — addendum de reproductibilité

Cette version ajoute les exports GT150 réels et synthétiques ainsi que les poids entraînés après la publication initiale du code. Les passages plus anciens indiquant que les données ne sont pas incluses décrivent **l'état de la première release** et ne sont donc plus à jour sur la branche de publication des données.

- Source : **Google Trends** — https://trends.google.com/ ; indicateurs relatifs 0–100, **pas** des volumes de vente.
- Collecte technique : 147 concepts / 59 784 lignes, cinq marchés ; les rejets et la provenance technique sont conservés. Le statut TECH_PASS n'implique pas validation métier.
- Partitions réelles : TRAIN 94 (38 070), TEST 23 (10 058), validation historique 30 (11 656) ; partitions disjointes.
- Synthétique : 400 concepts développement et 200 scénarios du test final **déjà consommé** ; et 32 ambiguïtés d'entraînement spécifiques. Ne pas traiter la réserve de 200 comme test encore indépendant.
- Modèle V4.3 : SHA-256 `{MODEL_SHA}`.
- Résultat final 95,83 % sur **120 scénarios synthétiques**, pas sur les 23 TEST réels sans vérité terrain indépendante.
- Le script historique `verifier_depot_git.py` était un contrôle anti-publication de la première release ; il refusera volontairement ces données. La publication volontaire se contrôle via `preparer_publication_donnees.py inspect`.

**Droits :** Google indique que ses données peuvent être utilisées avec attribution, sous réserve de ses Conditions d'utilisation. La diffusion en masse des extractions et tout contenu tiers doit être vérifiée pour la méthode de collecte utilisée.
""",encoding='utf-8')
 provenance=M2/'provenance/manifest_publication_donnees.json';provenance.parent.mkdir(parents=True,exist_ok=True)
 provenance.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
 subprocess.run(['git','add','--','M2/tools/preparer_publication_donnees.py','M2/docs/STATUT_PUBLICATION_DONNEES_GT150.md','M2/provenance/manifest_publication_donnees.json'],cwd=REPO,check=True)
 for rel in DATA_REL:
  subprocess.run(['git','add','-f','-A','--',rel],cwd=REPO,check=True)
 staged=subprocess.run(['git','diff','--cached','--name-only'],cwd=REPO,text=True,capture_output=True,check=True).stdout.splitlines()
 print(json.dumps({'status':'PREPARE_DANS_INDEX_GIT_NON_POUSSE','n_files_staged':len(staged),'n_data_folders':len(DATA_REL),'git_repo':str(REPO),'note':'Aucune publication en ligne effectuee; contrôler git diff --cached --stat puis commit/push'},ensure_ascii=False,indent=2))

if __name__=='__main__':
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('command',choices=['prepare','inspect','stage'])
 ap.add_argument('--confirm-public',action='store_true')
 args=ap.parse_args()
 if args.command=='prepare':prepare()
 elif args.command=='inspect':inspect()
 else:stage(args.confirm_public)
