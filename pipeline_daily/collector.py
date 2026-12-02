"""Pipeline d'acquisition versionnee de CSV reels fournis par un export autorise.

Il ne collecte PAS Google Trends par magie : il importe et controle des exports
produits par un fournisseur en amont. Chaque fichier original est preserve.
"""
from __future__ import annotations
import argparse
import csv
from datetime import datetime, date, timezone
import hashlib
import json
import os
import shutil
from pathlib import Path
import re
import sqlite3
from urllib.parse import urlparse
from urllib.request import Request, urlopen

NEEDED={'topic_id','country_iso2','period_start','value','normalization_scope',
        'source_url','collected_at','provider','is_synthetic'}
PROVIDERS={'manual_export','licensed_api','approved_alpha','internal_export'}
MARKETS={'FR','US','JP','KR','AE'}


def _date(s):
    try:return date.fromisoformat(str(s)[:10])
    except (ValueError,TypeError) as e:raise ValueError('collected_at/date invalide') from e


def _month(s):
    if not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])',s or ''):raise ValueError('period_start attendu YYYY-MM')
    return date(int(s[:4]),int(s[5:7]),1)


def validate_csv(path:Path):
    if not path.is_file() or path.suffix.lower()!='.csv':raise ValueError('CSV requis')
    if path.stat().st_size>30_000_000:raise ValueError('CSV trop volumineux (>30 Mo)')
    with path.open(encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if not reader.fieldnames or not NEEDED.issubset(set(reader.fieldnames)):
            raise ValueError(f'Colonnes requises manquantes: {sorted(NEEDED-set(reader.fieldnames or []))}')
        rows=list(reader)
    if not rows:raise ValueError('Aucune observation')
    keys=set();clean=[]
    for i,r in enumerate(rows,2):
        topic=str(r['topic_id']).strip().lower()
        market=str(r['country_iso2']).strip().upper()
        if not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{1,99}',topic):raise ValueError(f'Ligne {i}: topic_id incorrect')
        if market not in MARKETS:raise ValueError(f'Ligne {i}: marche incorrect')
        per=_month(str(r['period_start']).strip())
        collected=_date(str(r['collected_at']).strip())
        if per>collected:raise ValueError(f'Ligne {i}: observation future')
        try:v=float(r['value'])
        except (ValueError,TypeError) as e:raise ValueError(f'Ligne {i}: valeur incorrecte') from e
        from math import isfinite
        if not isfinite(v) or not 0<=v<=100:raise ValueError(f'Ligne {i}: indice hors 0-100')
        scope=str(r['normalization_scope']).strip()
        if len(scope)<8 or len(scope)>300:raise ValueError(f'Ligne {i}: scope de normalisation absent/incorrect')
        provider=str(r['provider']).strip()
        if provider not in PROVIDERS:raise ValueError(f'Ligne {i}: fournisseur non autorise')
        if str(r['is_synthetic']).strip().lower() not in ('false','0','no'):
            raise ValueError(f'Ligne {i}: synthetique interdit')
        url=str(r['source_url']).strip();u=urlparse(url)
        if u.scheme!='https' or not u.hostname or u.username or u.password:
            raise ValueError(f'Ligne {i}: URL source HTTPS obligatoire')
        key=(topic,market,per.isoformat(),scope)
        if key in keys:raise ValueError(f'Ligne {i}: doublon dans un meme snapshot')
        keys.add(key)
        clean.append((topic,market,per.isoformat()[:7],v,scope,url,collected.isoformat(),provider))
    return clean


def setup_db(db:Path):
    db.parent.mkdir(parents=True,exist_ok=True)
    con=sqlite3.connect(db)
    con.executescript('''
    PRAGMA foreign_keys=ON;
    CREATE TABLE IF NOT EXISTS snapshots (
      sha256 TEXT PRIMARY KEY,filename TEXT NOT NULL,ingested_utc TEXT NOT NULL,
      observations INTEGER NOT NULL,provider TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS observations (
      snapshot_sha256 TEXT NOT NULL,topic_id TEXT NOT NULL,country_iso2 TEXT NOT NULL,
      period_start TEXT NOT NULL,value REAL NOT NULL,normalization_scope TEXT NOT NULL,
      source_url TEXT NOT NULL,collected_at TEXT NOT NULL,provider TEXT NOT NULL,
      PRIMARY KEY(snapshot_sha256,topic_id,country_iso2,period_start,normalization_scope),
      FOREIGN KEY(snapshot_sha256) REFERENCES snapshots(sha256));
    CREATE INDEX IF NOT EXISTS obs_lookup ON observations(topic_id,country_iso2,period_start);
    ''')
    return con


def import_new(inbox:Path,db:Path,archive:Path|None=None):
    if not inbox.is_dir():raise ValueError(f'Dossier d exports absent: {inbox}')
    con=setup_db(db);files=sorted(inbox.glob('*.csv'))
    successes=[];already=[];errors=[];new_rows=0
    try:
        for path in files:
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
            if con.execute('SELECT 1 FROM snapshots WHERE sha256=?',(digest,)).fetchone():
                already.append(path.name);continue
            try:
                rows=validate_csv(path)
                if archive is not None:
                    archive.mkdir(parents=True,exist_ok=True)
                    archived=archive/(digest+'.csv')
                    if not archived.exists():
                        temp=archive/(digest+'.tmp')
                        shutil.copyfile(path,temp)
                        if hashlib.sha256(temp.read_bytes()).hexdigest()!=digest:
                            temp.unlink(missing_ok=True)
                            raise ValueError('archive SHA mismatch')
                        temp.replace(archived)
                now=datetime.now(timezone.utc).isoformat()
                with con:
                    con.execute('INSERT INTO snapshots VALUES (?,?,?,?,?)',
                                (digest,path.name,now,len(rows),rows[0][-1]))
                    con.executemany('INSERT INTO observations VALUES (?,?,?,?,?,?,?,?,?)',
                        [(digest,*r) for r in rows])
                successes.append({'file':path.name,'sha256':digest,'rows':len(rows)})
                new_rows+=len(rows)
            except (ValueError,sqlite3.Error,OSError) as exc:
                errors.append({'file':path.name,'error':str(exc)})
    finally:con.close()
    return {'status':('IMPORTED' if successes else 'WAITING_FOR_PROVIDER_EXPORT' if not files else 'NO_NEW_VALID_SNAPSHOTS'),
            'new_snapshots':successes,'unchanged_files':already,'rejected_files':errors,
            'new_observations':new_rows,'note':'GT retrospective normalized by scope; snapshots not mixed or appended to the frozen GT150.'}


def notify_pipeline(url:str,api_key:str):
    parsed=urlparse(url)
    if not (parsed.scheme=='https' or (parsed.scheme=='http' and parsed.hostname in ('127.0.0.1','localhost'))):
        raise ValueError('Pipeline URL must be HTTPS or local loopback')
    req=Request(url,data=b'{"source":"GT150_DAILY_IMPORT","dataset":"operational_snapshots"}',
        method='POST',headers={'Content-Type':'application/json',**({'x-sillage-api-key':api_key} if api_key else {})})
    with urlopen(req,timeout=45) as resp:
        if not 200<=resp.status<300:raise RuntimeError('Pipeline returned '+str(resp.status))
        return {'http_status':resp.status}


def main():
    ap=argparse.ArgumentParser(description='SILLAGE daily controlled CSV collector - NO provider fetching')
    ap.add_argument('--inbox',type=Path,default=Path('pipeline_daily/data/inbox'))
    ap.add_argument('--db',type=Path,default=Path('pipeline_daily/data/snapshots.sqlite3'))
    ap.add_argument('--report',type=Path,default=Path('pipeline_daily/data/last_run.json'))
    ap.add_argument('--archive',type=Path,default=Path('pipeline_daily/data/archive'))
    ap.add_argument('--pipeline-url',default=os.getenv('SILLAGE_PIPELINE_RUN_URL',''))
    a=ap.parse_args()
    result=import_new(a.inbox,a.db,a.archive)
    if result['new_observations'] and a.pipeline_url:
        try:result['pipeline_trigger']=notify_pipeline(a.pipeline_url,os.getenv('SILLAGE_SHARED_API_KEY',''))
        except Exception as e:result['pipeline_trigger_error']=str(e)
    else:result['pipeline_trigger']='NOT_TRIGGERED_NO_NEW_DATA_OR_NO_URL'
    result['run_utc']=datetime.now(timezone.utc).isoformat()
    a.report.parent.mkdir(parents=True,exist_ok=True)
    tmp=a.report.with_suffix('.tmp');tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');tmp.replace(a.report)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if result['rejected_files'] or result.get('pipeline_trigger_error'):
        raise SystemExit(2)
if __name__=='__main__':main()
