from pathlib import Path
import csv
import sqlite3
from pipeline_daily.collector import import_new,validate_csv

def write(path,rows):
    names=['topic_id','country_iso2','period_start','value','normalization_scope','source_url','collected_at','provider','is_synthetic']
    with path.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=names);w.writeheader();w.writerows(rows)

def sample(**changes):
    r=dict(topic_id='matcha',country_iso2='FR',period_start='2026-10',value='42',
        normalization_scope='2026-12-02-FR-matcha-12mo-expA',source_url='https://trends.google.com/explore',
        collected_at='2026-12-02',provider='manual_export',is_synthetic='false')
    r.update(changes);return r

def test_first_import_and_idempotent(tmp_path):
    inbox=tmp_path/'in';inbox.mkdir();write(inbox/'a.csv',[sample()]);db=tmp_path/'db.sqlite'
    a=import_new(inbox,db);assert a['new_observations']==1
    b=import_new(inbox,db);assert b['new_observations']==0
    c=sqlite3.connect(db)
    assert c.execute('SELECT COUNT(*) FROM observations').fetchone()[0]==1
    c.close()

def test_invalid_scope_rejected(tmp_path):
    inbox=tmp_path/'in';inbox.mkdir();write(inbox/'a.csv',[sample(normalization_scope='')])
    a=import_new(inbox,tmp_path/'s.sqlite');assert a['new_observations']==0 and a['rejected_files']

def test_synthetic_and_future_rejected(tmp_path):
    inbox=tmp_path/'in';inbox.mkdir();write(inbox/'a.csv',[sample(is_synthetic='true')])
    write(inbox/'b.csv',[sample(period_start='2027-01')])
    a=import_new(inbox,tmp_path/'s.sqlite');assert len(a['rejected_files'])==2

def test_multiple_exports_separate_scopes(tmp_path):
    inbox=tmp_path/'in';inbox.mkdir();write(inbox/'a.csv',[sample()])
    write(inbox/'b.csv',[sample(normalization_scope='2026-12-02-FR-matcha-24mo-expB')])
    a=import_new(inbox,tmp_path/'s.sqlite');assert a['new_observations']==2
    c=sqlite3.connect(tmp_path/'s.sqlite');assert c.execute('SELECT COUNT(*) FROM observations').fetchone()[0]==2;c.close()

def test_absence_provider_no_fabricated_rows(tmp_path):
    inbox=tmp_path/'in';inbox.mkdir()
    a=import_new(inbox,tmp_path/'s.sqlite')
    assert a['status']=='WAITING_FOR_PROVIDER_EXPORT' and a['new_observations']==0
