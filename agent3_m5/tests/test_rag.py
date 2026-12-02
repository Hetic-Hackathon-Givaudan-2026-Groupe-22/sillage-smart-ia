import json
from pathlib import Path
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from agent3_m5.ingest import ingest_dir
from agent3_m5.retrieval import load_index,search
from agent3_m5.router import router
from agent3_m5 import llm_qwen


def mk_file(path:Path,published='2026-08-01',available='2026-08-01',content=None):
    row={'doc_id':'test-document','title':'Cacao et matcha, document test interne',
         'published_at':published,'available_at':available,'source_url':'https://example.org/doc',
         'rights_status':'internal_use_approved','source_type':'TEST_ONLY',
         'topic_ids':['matcha'],'markets':['FR'],
         'content':content or 'Document fictif de test logiciel. Le matcha est cité dans une catégorie de produits; aucune vente n’est alléguée.'}
    path.write_text(json.dumps(row,ensure_ascii=False)+'\n',encoding='utf-8')


def test_ingest_and_retrieve(tmp_path):
    raw=tmp_path/'raw';raw.mkdir();mk_file(raw/'test.jsonl')
    out=tmp_path/'index.jsonl'
    manifest=ingest_dir(raw,out)
    assert manifest['n_chunks']==1
    hits=search(load_index(out),'matcha produits','matcha',['FR'],'2026-10',strict_historical=True)
    assert len(hits)==1 and hits[0]['source_url']=='https://example.org/doc'
    assert search(load_index(out),'matcha','pistachio',['FR'],'2026-10')==[]


def test_future_publication_blocked(tmp_path):
    raw=tmp_path/'raw';raw.mkdir();mk_file(raw/'t.jsonl',published='2026-12-01',available='2026-12-01')
    out=tmp_path/'index.jsonl';ingest_dir(raw,out)
    assert search(load_index(out),'matcha','matcha',['FR'],'2026-10')==[]


def test_future_availability_blocked(tmp_path):
    raw=tmp_path/'raw';raw.mkdir();mk_file(raw/'t.jsonl',published='2026-08-01',available='2026-12-01')
    out=tmp_path/'index.jsonl';ingest_dir(raw,out)
    assert search(load_index(out),'matcha','matcha',['FR'],'2026-10',strict_historical=True)==[]


def test_rights_unapproved_excluded(tmp_path):
    raw=tmp_path/'raw';raw.mkdir();mk_file(raw/'t.jsonl')
    p=raw/'t.jsonl';r=json.loads(p.read_text());r['rights_status']='unknown';p.write_text(json.dumps(r))
    manifest=ingest_dir(raw,tmp_path/'index.jsonl')
    assert manifest['n_chunks']==0 and manifest['errors']


def test_no_document_no_llm(tmp_path,monkeypatch):
    monkeypatch.setenv('SILLAGE_M5_INDEX',str(tmp_path/'missing.jsonl'))
    app=FastAPI();app.include_router(router);client=TestClient(app)
    response=client.post('/v1/agent3/report',json={'topic_id':'matcha','as_of_month':'2026-10',
        'question':'Quelles preuves sont disponibles ?'})
    assert response.status_code==200
    assert response.json()['status']=='NO_VERIFIABLE_DOCUMENT'


def test_production_no_key_fails_closed(tmp_path,monkeypatch):
    monkeypatch.setenv('SILLAGE_ENV','production')
    monkeypatch.delenv('SILLAGE_SHARED_API_KEY',raising=False)
    monkeypatch.setenv('SILLAGE_M5_INDEX',str(tmp_path/'none'))
    app=FastAPI();app.include_router(router)
    r=TestClient(app).post('/v1/agent3/report',json={'topic_id':'matcha',
        'as_of_month':'2026-10','question':'Preuves disponibles ?'})
    assert r.status_code==503


def test_key_auth(tmp_path,monkeypatch):
    monkeypatch.setenv('SILLAGE_ENV','production')
    monkeypatch.setenv('SILLAGE_SHARED_API_KEY','secret-test-key')
    monkeypatch.setenv('SILLAGE_M5_INDEX',str(tmp_path/'missing'))
    app=FastAPI();app.include_router(router);client=TestClient(app)
    q={'topic_id':'matcha','as_of_month':'2026-10','question':'Quelles preuves ?'}
    assert client.post('/v1/agent3/report',json=q).status_code==401
    assert client.post('/v1/agent3/report',json=q,headers={'x-sillage-api-key':'secret-test-key'}).status_code==200


def test_modelstudio_requires_approval(monkeypatch):
    monkeypatch.setenv('SILLAGE_QWEN_PROVIDER','modelstudio')
    monkeypatch.setenv('SILLAGE_QWEN_MODEL','qwen3.5-flash')
    monkeypatch.setenv('SILLAGE_QWEN_BASE_URL','https://example.org/v1')
    monkeypatch.setenv('SILLAGE_QWEN_API_KEY','fake')
    monkeypatch.setenv('SILLAGE_ALLOW_EXTERNAL_DOCUMENTS','false')
    with pytest.raises(ValueError):llm_qwen.config()


def test_unknown_citation_rejected(monkeypatch):
    monkeypatch.setenv('SILLAGE_QWEN_PROVIDER','ollama')
    monkeypatch.setenv('SILLAGE_QWEN_MODEL','qwen3.5:9b')
    monkeypatch.setenv('SILLAGE_QWEN_BASE_URL','http://127.0.0.1:11434/v1')
    # Simule l'API native Ollama sans connexion reseau.
    import io
    import json
    import urllib.request

    class FakeResponse:
        def __enter__(self):
            return io.BytesIO(json.dumps({
                "message": {
                    "content": json.dumps({
                        "answer": "Bonjour",
                        "citation_ids": ["invented-id"],
                        "uncertainties": [],
                        "contradictions": []
                    })
                }
            }).encode("utf-8"))

        def __exit__(self, *args):
            return False

    def fake_urlopen(request, timeout=None):
        assert request.full_url.endswith("/api/chat")
        return FakeResponse()

    monkeypatch.setattr(
        urllib.request, "urlopen", fake_urlopen
    )
    e=[{'chunk_id':'real-id','title':'Real','published_at':'2026-08-01',
        'source_url':'https://example.org','page':1,'excerpt':'matcha research'}]
    o=llm_qwen.generate('matcha?',e,None,None)
    assert o['status']=='INVALID_CITATIONS'


def test_pdf_page_provenance(tmp_path):
    fitz = pytest.importorskip('fitz')
    raw=tmp_path/'raw';raw.mkdir()
    pdf=fitz.open(); page=pdf.new_page()
    page.insert_text((30,80),'This PDF is exclusively a software integration test about matcha and food products.')
    pdf.save(str(raw/'archive.pdf'));pdf.close()
    meta={'doc_id':'pdf-test','title':'PDF test only','published_at':'2026-07-01',
        'available_at':'2026-07-01','source_url':'https://example.org/pdf',
        'rights_status':'internal_use_approved','source_type':'TEST_ONLY',
        'topic_ids':['matcha'],'markets':['FR']}
    (raw/'archive.pdf.meta.json').write_text(json.dumps(meta))
    dst=tmp_path/'index.jsonl';m=ingest_dir(raw,dst)
    assert m['n_chunks']>=1
    rows=load_index(dst)
    assert rows[0]['page']==1
    assert rows[0]['source_url']=='https://example.org/pdf'


def test_reject_future_agent_context(tmp_path,monkeypatch):
    monkeypatch.setenv('SILLAGE_M5_INDEX',str(tmp_path/'missing'))
    app=FastAPI();app.include_router(router);client=TestClient(app)
    q={'topic_id':'matcha','as_of_month':'2026-10','question':'Preuves disponibles ?',
        'agent1_payload':{'topic_id':'matcha','as_of_month':'2026-12'}}
    assert client.post('/v1/agent3/report',json=q).status_code==422


def test_only_one_router_exported():
    import agent3_m5.router as m
    assert isinstance(m.router, type(router))
    assert not hasattr(m, 'app')
