import json
from pathlib import Path
from agent3_m5.hybrid import retrieve
from agent3_m5 import vector_store

def sample(id,topic='matcha',published='2026-08-01',available='2026-08-01'):
    return {'doc_id':'t_'+id,'chunk_id':id,'title':'Matcha trends',
        'topic_ids':[topic],'markets':['FR'],'published_at':published,'available_at':available,
        'source_url':'https://example.org','source_type':'TEST_ONLY',
        'rights_status':'internal_use_approved','page':1,'text':'Matcha products and beverages in France are discussed by an article.'}

def test_lexical_and_future_filtered(monkeypatch):
    monkeypatch.setenv('SILLAGE_M5_RETRIEVAL','lexical')
    records=[sample('real'),sample('future',published='2027-01-01',available='2027-01-01')]
    result,method=retrieve(records,'matcha products','matcha',['FR'],'2026-10',top_k=3)
    assert method=='LEXICAL_BM25'
    assert [x['chunk_id'] for x in result]==['real']

def test_hybrid_fallback_explicit(monkeypatch):
    monkeypatch.setenv('SILLAGE_M5_RETRIEVAL','hybrid')
    monkeypatch.setenv('SILLAGE_M5_REQUIRE_VECTOR','false')
    def fail(*a,**k):raise RuntimeError('index absent')
    monkeypatch.setattr('agent3_m5.hybrid.vector_search',fail)
    rows,method=retrieve([sample('real')],'matcha','matcha',['FR'],'2026-10')
    assert rows and 'FALLBACK' in method

def test_vector_fail_closed_if_required(monkeypatch):
    monkeypatch.setenv('SILLAGE_M5_RETRIEVAL','hybrid')
    monkeypatch.setenv('SILLAGE_M5_REQUIRE_VECTOR','true')
    def fail(*a,**k):raise RuntimeError('index absent')
    monkeypatch.setattr('agent3_m5.hybrid.vector_search',fail)
    import pytest
    with pytest.raises(RuntimeError):retrieve([sample('real')],'matcha','matcha',['FR'],'2026-10')

def test_vector_search_never_returns_future_or_other_topic(monkeypatch,tmp_path):
    docs=[sample('ok'),sample('later',published='2027-01-01',available='2027-01-01'),sample('other',topic='cacao')]
    raw=tmp_path/'index.jsonl'
    raw.write_text(''.join(json.dumps(x)+'\n' for x in docs),encoding='utf-8')
    import hashlib
    manifest=tmp_path/'manifest.json'
    manifest.write_text(json.dumps({'source_sha256':hashlib.sha256(raw.read_bytes()).hexdigest(),
        'collection_name':'test','embedding_model':'nomic-embed-text'}))
    monkeypatch.setattr(vector_store,'manifest_path',lambda:manifest)
    monkeypatch.setenv('SILLAGE_M5_INDEX',str(raw))
    monkeypatch.setenv('SILLAGE_EMBED_MODEL','nomic-embed-text')
    monkeypatch.setattr(vector_store,'embed_ollama',lambda *a,**k:[[1.0,0.0,0.0]])
    class Col:
        def get(self,ids,include):
            assert ids==['ok']
            return {'ids':ids,'embeddings':[[1.0,0.0,0.0]]}
    class Client:
        def get_collection(self,*args):return Col()
    monkeypatch.setattr(vector_store,'chroma_client',lambda:Client())
    rows=vector_store.vector_search(docs,'matcha','matcha',['FR'],'2026-10')
    assert [x['chunk_id'] for x in rows]==['ok']
