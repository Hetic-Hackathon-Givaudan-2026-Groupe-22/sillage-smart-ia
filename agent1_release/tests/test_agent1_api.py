"""Contract & security tests. Do not retrain M2/M3 or consume TEST23 here."""
import json
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from agent1_release.central_api_example import app
from agent1_release.m1_input import selected_from_events,selected_from_csv
from agent1_release.settings import Settings
from agent1_release.models_runtime import runtime_status

client=TestClient(app)

def test_single_api_and_18_real_cases():
    assert client.get('/health').json()['api_instances']==1
    p=client.get('/v1/agent1/health').json()
    assert p['service']=='SILLAGE_AGENT1_M1_M2_M3'
    assert p['demo_real_cases']==18

def test_demo_real_matcha():
    res=client.post('/v1/agent1/demo/analyze',json={'topic_id':'matcha','country_iso2':'FR'})
    assert res.status_code==200
    x=res.json()
    assert x['decision_final']=='MAINTIEN_RELATIF_PROBABLE_6M'
    assert x['execution_mode'].startswith('PRECOMPUTED')
    assert x['human_decision_required'] is True
    assert x['llm']['llm_used'] is False

def test_demo_404_unknown_and_fade_review():
    assert client.post('/v1/agent1/demo/analyze',json={'topic_id':'unknown','country_iso2':'FR'}).status_code==404
    k=client.post('/v1/agent1/demo/analyze',json={'topic_id':'matcha','country_iso2':'KR'}).json()
    assert k['decision_final']=='RISQUE_ESSOUFFLEMENT_A_VERIFIER'
    assert k['human_decision_required']

def test_m1_real_event_is_checked():
    event={'ingredient':'matcha','country':'FR','date':'2026-05-01',
           'source':'google_trends_ui','is_new_emergence':True,'is_synthetic':False}
    a=selected_from_events([event], '2026-10')
    assert list(a.topic_id)==['matcha'] and a.iloc[0].as_of=='2026-05'
    with pytest.raises(ValueError):selected_from_events([dict(event,is_synthetic=True)],'2026-10')
    with pytest.raises(ValueError):selected_from_events([dict(event,date='2026-11-01')],'2026-10')

def test_m1_real_p0_source_has_four_topics():
    p=Path(__file__).resolve().parents[2]/'M2/integration_m1/m1_p0_4_signaux_reels_extrait.csv'
    s=selected_from_csv(p,'2026-10')
    assert set(s.topic_id)=={'dalgona_coffee','dubai_chocolate','matcha','pistachio'}

def test_dynamic_requires_actual_runtime_not_fake_data(monkeypatch):
    from agent1_release import router
    def no_runtime(*args):raise FileNotFoundError('Frozen M2 model absent')
    monkeypatch.setattr(router,'get_frozen_runtime',no_runtime)
    x=client.post('/v1/agent1/run',json={'as_of_month':'2026-10'})
    assert x.status_code==503
    assert 'Frozen runtime artifact' in x.text

def test_wrong_asof_rejected():
    assert client.post('/v1/agent1/run',json={'as_of_month':'2026-11'}).status_code==422

def test_prod_key_required(monkeypatch):
    monkeypatch.setenv('SILLAGE_ENV','production')
    monkeypatch.setenv('SILLAGE_AGENT1_API_KEY','absolutely-long-test-secret')
    assert client.post('/v1/agent1/demo/analyze',json={'topic_id':'matcha','country_iso2':'FR'}).status_code==401
    x=client.post('/v1/agent1/demo/analyze',headers={'X-Sillage-Api-Key':'absolutely-long-test-secret'},
                  json={'topic_id':'matcha','country_iso2':'FR'})
    assert x.status_code==200

def test_no_production_without_key(monkeypatch):
    monkeypatch.setenv('SILLAGE_ENV','production')
    monkeypatch.delenv('SILLAGE_AGENT1_API_KEY',raising=False)
    assert client.post('/v1/agent1/run',json={'as_of_month':'2026-10'}).status_code==503

def test_no_untrusted_external_payload_endpoint():
    assert client.post('/v1/agent/from-pipeline',json={'case':{}}).status_code==404
