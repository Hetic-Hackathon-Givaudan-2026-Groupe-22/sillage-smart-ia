"""Index vectoriel local ChromaDB + embeddings Ollama; ne telecharge aucun document.

La selection temporelle, documentaire et droits est faite AVANT le ranking semantique.
Les embeddings sont consultes seulement pour les IDs admissibles.
"""
from __future__ import annotations
import hashlib
import json
import math
import os
from pathlib import Path
from urllib.request import Request, urlopen
from .retrieval import load_index, cutoff_end


def embed_ollama(inputs: list[str], model: str | None = None):
    if not inputs:
        return []
    model = model or os.getenv('SILLAGE_EMBED_MODEL', 'nomic-embed-text')
    base = os.getenv('SILLAGE_OLLAMA_HOST', 'http://127.0.0.1:11434').rstrip('/')
    if base not in ('http://127.0.0.1:11434','http://localhost:11434'):
        raise ValueError('Ollama doit rester local sur le port 11434')
    data = json.dumps({'model': model, 'input': inputs}).encode('utf-8')
    req = Request(base + '/api/embed', data=data, headers={'Content-Type':'application/json'}, method='POST')
    with urlopen(req, timeout=float(os.getenv('SILLAGE_EMBED_TIMEOUT', '90'))) as resp:
        out = json.load(resp)
    vectors = out.get('embeddings')
    if not isinstance(vectors, list) or len(vectors) != len(inputs):
        raise ValueError('Reponse embeddings incomplete')
    for vector in vectors:
        if not isinstance(vector, list) or len(vector) < 8 or not all(isinstance(v, (int,float)) and math.isfinite(v) for v in vector):
            raise ValueError('Embedding invalide')
    return vectors


def chroma_client():
    try:
        import chromadb
    except ImportError as e:
        raise RuntimeError('Installer agent3_m5/requirements-vector.txt (chromadb)') from e
    return chromadb.PersistentClient(path=os.getenv('SILLAGE_CHROMA_PATH','agent3_m5/data/chroma_db'))


def manifest_path():
    return Path(os.getenv('SILLAGE_M5_VECTOR_MANIFEST','agent3_m5/data/vector_manifest.json'))


def build_vector_index(index_path: Path, batch_size: int=20):
    index_path = Path(index_path)
    if not index_path.is_file():
        raise FileNotFoundError(index_path)
    docs = load_index(index_path)
    if not docs:
        raise ValueError('Index documentaire vide. Charger les vrais documents OFF/CAA en premier.')
    ids = [str(x['chunk_id']) for x in docs]
    if len(set(ids)) != len(ids):
        raise ValueError('chunk_id dupliques')
    digest = hashlib.sha256(index_path.read_bytes()).hexdigest()
    model = os.getenv('SILLAGE_EMBED_MODEL','nomic-embed-text')
    client = chroma_client()
    collection = client.get_or_create_collection('sillage_m5_documents')
    # Index entier remis a plat seulement apres validation de tous les textes/embeddings.
    # Pour preserver l'ancien index en cas d'erreur, construire une nouvelle collection versionnee.
    collection_name = 'sillage_m5_' + digest[:20]
    collection = client.get_or_create_collection(collection_name)
    for i in range(0,len(docs),batch_size):
        batch=docs[i:i+batch_size]
        vec=embed_ollama([d['text'] for d in batch],model=model)
        collection.upsert(ids=[d['chunk_id'] for d in batch],
            embeddings=vec,
            documents=[d['text'] for d in batch],
            metadatas=[{'doc_id':d['doc_id'],'available_at':d['available_at'],
              'chunk_id':d['chunk_id'], 'source_url':d['source_url']} for d in batch])
    report={'status':'VECTOR_INDEX_READY','source_sha256':digest,'collection_name':collection_name,
            'embedding_model':model,'n_chunks':len(docs),'index_path':str(index_path)}
    dst=manifest_path();dst.parent.mkdir(parents=True,exist_ok=True)
    # Atomic write - one manifest now points to the fully populated collection.
    tmp=dst.with_suffix('.tmp');tmp.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8');tmp.replace(dst)
    return report


def vector_search(index: list[dict],question: str,topic_id: str,markets: list[str],as_of_month: str,top_k=5,strict_historical=True):
    p=manifest_path()
    if not p.is_file():
        raise RuntimeError('VECTOR_NOT_READY: run build_vectors')
    m=json.loads(p.read_text(encoding='utf-8'))
    source=Path(os.getenv('SILLAGE_M5_INDEX','agent3_m5/data/index.jsonl'))
    if not source.is_file() or hashlib.sha256(source.read_bytes()).hexdigest()!=m['source_sha256']:
        raise RuntimeError('VECTOR_STALE: source index change, reconstruire le vecteur')
    if os.getenv('SILLAGE_EMBED_MODEL','nomic-embed-text')!=m['embedding_model']:
        raise RuntimeError('VECTOR_MODEL_MISMATCH')
    cutoff=cutoff_end(as_of_month)
    allowed={d['chunk_id']:d for d in index if d['published_at']<=cutoff
            and (not strict_historical or d['available_at']<=cutoff)
            and (not d.get('topic_ids') or topic_id in d['topic_ids'])
            and (not markets or not d.get('markets') or set(markets).intersection(d['markets']))
            and d.get('rights_status') in ('public_reuse_approved','internal_use_approved')}
    if not allowed:return []
    if len(allowed)>8000:
        raise RuntimeError('VECTOR_TOO_MANY_CANDIDATES: partitionner le corpus')
    collection=chroma_client().get_collection(m['collection_name'])
    # Renvoie uniquement les embeddings des passages ADMISSIBLES ; pas de recherche globale
    # qui pourrait faire remonter un document posterieur a as_of.
    data=collection.get(ids=list(allowed),include=['embeddings'])
    ids=data.get('ids') or []
    vectors=data.get('embeddings')
    if vectors is None or len(ids)!=len(vectors) or len(ids)!=len(allowed):
        raise RuntimeError('VECTOR_INCOMPLETE_COLLECTION')
    q=embed_ollama([question+' '+topic_id.replace('_',' ')],model=m['embedding_model'])[0]
    qnorm=math.sqrt(sum(x*x for x in q)) or 1.0
    ranked=[]
    for uid,embedding in zip(ids,vectors):
        if len(embedding)!=len(q):raise RuntimeError('VECTOR_DIMENSION_MISMATCH')
        norm=math.sqrt(sum(float(v)**2 for v in embedding)) or 1.0
        sim=sum(float(a)*float(b) for a,b in zip(q,embedding))/(qnorm*norm)
        ranked.append((float(sim),uid))
    ranked.sort(key=lambda t:(-t[0],t[1]))
    out=[]
    for score,uid in ranked[:top_k]:
        d=allowed[uid]
        out.append({'chunk_id':uid,'doc_id':d['doc_id'],'title':d['title'],
                    'published_at':d['published_at'],'available_at':d['available_at'],
                    'source_url':d['source_url'],'source_type':d['source_type'],
                    'markets':d.get('markets',[]),'topic_ids':d.get('topic_ids',[]),
                    'page':d.get('page'),'score':round(score,6),
                    'excerpt':d['text'][:1100],'rights_status':d['rights_status']})
    return out
