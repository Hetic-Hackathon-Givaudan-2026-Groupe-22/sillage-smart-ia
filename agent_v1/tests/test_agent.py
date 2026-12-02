from pathlib import Path
import json
import pytest
from fastapi.testclient import TestClient
from agent_v1.main import app
from agent_v1.core import load_cases,build_advice
from agent_v1.retrieval import retrieve, load_documents

def test_18_actual_development_cases():
    cases=load_cases()
    assert len(cases)==18
    assert len({k[0] for k in cases})==4
    assert all(v.get('human_decision_required') is True for v in cases.values())

def test_fade_non_automatic_and_no_document_claim():
    cases=load_cases()
    c=cases[('matcha','KR','2026-10')]
    result=build_advice(c,docs=[])
    assert result['decision_final']=='RISQUE_ESSOUFFLEMENT_A_VERIFIER'
    assert result['human_decision_required'] is True
    assert result['documents_retrieved']==[]
    assert result['business_certified'] is False

def test_source_date_guard_and_market_scoping():
    ds=[{'doc_id':'a1','title':'Matcha en France','published_at':'2026-07-12',
       'source_url':'https://example.org/a','content':'matcha France ventes et boissons',
       'topic_ids':['matcha'],'markets':['FR']},
       {'doc_id':'b1','title':'Matcha au Japon','published_at':'2027-01-11',
       'source_url':'https://example.org/b','content':'matcha Japon',
       'topic_ids':['matcha'],'markets':['JP']}]
    got=retrieve(ds,'matcha','FR','2026-10','matcha',4)
    assert [g['doc_id'] for g in got]==['a1']
    assert retrieve(ds,'matcha','JP','2026-10','matcha',4)==[]

def test_invalid_document_rejected(tmp_path):
    p=tmp_path/'bad.jsonl'
    p.write_text(json.dumps({'doc_id':'evil','title':'x','published_at':'2026-01-01',
      'source_url':'file:///etc/passwd','content':'content'}),encoding='utf-8')
    with pytest.raises(ValueError):load_documents(p)

def test_api_health_and_real_case():
    c=TestClient(app)
    assert c.get('/health').json()['n_real_cases']==18
    r=c.post('/v1/agent/analyze',json={'topic_id':'matcha','country_iso2':'FR'})
    assert r.status_code==200
    d=r.json()
    assert d['decision_final']=='MAINTIEN_RELATIF_PROBABLE_6M'
    assert d['documentary_status']=='NO_DOCUMENTS_LOADED_OR_MATCHED'
    assert d['llm']['llm_used'] is False

def test_unknown_topic_never_fabricated():
    c=TestClient(app)
    r=c.post('/v1/agent/analyze',json={'topic_id':'imaginary','country_iso2':'FR'})
    assert r.status_code==404

def test_scientific_archive_integrity_and_case_separation():
    import hashlib
    from pathlib import Path
    import pandas as pd
    rel=Path(__file__).resolve().parents[2]/'M3'/'release_final_20261202'
    metrics=json.loads((rel/'outputs_test23/test23_metrics.json').read_text(encoding='utf-8'))
    blind=json.loads((rel/'outputs_test23/prediction_manifest.json').read_text(encoding='utf-8'))
    assert metrics['status']=='TEST23_FINAL_SCORED_ONCE_NO_REFIT'
    assert blind['test_labels_extracted'] is False
    assert blind['predictions_blind_sha256']==metrics['blind_predictions_sha256']
    assert hashlib.sha256((rel/'outputs_test23/predictions_blind.csv').read_bytes()).hexdigest()==blind['predictions_blind_sha256']
    test_topics=set(pd.read_csv(rel/'outputs_test23/test23_by_topic.csv').topic_id)
    agent_topics={k[0] for k in load_cases()}
    assert not (test_topics & agent_topics)
    assert not metrics['preregistered_exploratory_criteria']['precision_essoufflement_min_0_80']

def test_pipeline_entry_and_invalid_decision():
    c=TestClient(app)
    good=list(load_cases().values())[0]
    r=c.post('/v1/agent/from-pipeline',json={'case':good})
    assert r.status_code==200
    assert r.json()['runtime_input_attestation'].startswith('UNVERIFIED_BY_AGENT')
    bad=dict(good,decision_final='SUCCESS_COMMERCIAL_CERTIFIE')
    assert c.post('/v1/agent/from-pipeline',json={'case':bad}).status_code==422
