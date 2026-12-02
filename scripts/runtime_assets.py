"""Paquet local d'artefacts SILLAGE (jamais Git public sans droits)."""
import argparse, hashlib, json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BUNDLE = ROOT.parent / 'sillage-smart-ia-assets-LOCAL-NOT-PUBLIC.zip'
import sys
sys.path.insert(0, str(ROOT))
from agent1_release.settings import Settings
ADDITIONAL = (
    'agent_v1/data/operational_m3_v31_18_reels.json',
    'agent3_m5/data/staging/off_candidates.jsonl',
    'agent3_m5/data/staging/caa_candidates.jsonl',
)
def entries():
    result = []
    for name,p in Settings.from_env().paths().items():
        rel=p.resolve().relative_to(ROOT).as_posix()
        result.append((name,rel))
    result.extend(('additional',x) for x in ADDITIONAL)
    return result

def sha(data): return hashlib.sha256(data).hexdigest()
def pack(bundle):
    if bundle.exists(): raise SystemExit('Archive déjà existante : ' + str(bundle))
    paths=entries(); missing=[p for _,p in paths if not (ROOT/p).is_file()]
    if missing: raise SystemExit('Fichiers absents : ' + ', '.join(missing))
    manifest=[]
    with ZipFile(bundle,'w',ZIP_DEFLATED,compresslevel=5,allowZip64=True) as z:
        for role,rel in paths:
            data=(ROOT/rel).read_bytes()
            z.writestr(rel,data)
            manifest.append({'role':role,'path':rel,'bytes':len(data),'sha256':sha(data)})
        z.writestr('ASSET_MANIFEST.json',json.dumps({'version':1,'files':manifest},indent=2))
    print('Archive locale créée :', bundle, 'SHA256 :',sha(bundle.read_bytes()))
def restore(bundle):
    if not bundle.is_file(): raise SystemExit('Archive introuvable : '+str(bundle))
    with ZipFile(bundle) as z:
        manifest=json.loads(z.read('ASSET_MANIFEST.json'))
        wanted={p for _,p in entries()}
        records=manifest.get('files',[])
        if manifest.get('version')!=1 or {x.get('path') for x in records}!=wanted or len(records)!=len(wanted):
            raise SystemExit('Manifeste incomplet/non conforme')
        for x in records:
            rel=x['path']; data=z.read(rel)
            if len(data)!=x['bytes'] or sha(data)!=x['sha256']:
                raise SystemExit('Empreinte invalide : '+rel)
        for x in records:
            rel=x['path']; dst=ROOT/rel
            if dst.exists() and sha(dst.read_bytes())!=x['sha256']:
                raise SystemExit('Refus d’écraser un fichier différent : '+rel)
        for x in records:
            rel=x['path']; dst=ROOT/rel
            if not dst.exists():
                dst.parent.mkdir(parents=True,exist_ok=True)
                dst.write_bytes(z.read(rel))
            print('Conforme :',rel)
    print('12 ressources restaurées et contrôlées')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['pack','restore']);p.add_argument('--bundle',type=Path,default=DEFAULT_BUNDLE)
    a=p.parse_args();pack(a.bundle.resolve()) if a.action=='pack' else restore(a.bundle.resolve())
