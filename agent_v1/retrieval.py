"""Deterministic source retrieval with as-of and market filtering; no web calls."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import json, re, unicodedata
from datetime import date
from urllib.parse import urlparse


def tokens(value: str) -> set[str]:
    value = unicodedata.normalize('NFKD', value.lower())
    value = ''.join(c for c in value if not unicodedata.combining(c))
    return {t for t in re.findall(r'[a-z0-9]{2,}', value) if t not in
            {'des','les','une','pour','avec','dans','sur','est','and','the','this','que','par','une','aux'}}


def valid_source_url(url: str) -> bool:
    p = urlparse(url)
    return p.scheme in ('https','http') and bool(p.netloc) and not p.username and not p.password


def load_documents(path: Path) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    seen = set(); documents = []
    for number, line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(), 1):
        if not line.strip(): continue
        d = json.loads(line)
        for k in ('doc_id','title','published_at','source_url','content'):
            if not isinstance(d.get(k), str) or not d[k].strip():
                raise ValueError(f'{path}:{number} missing {k}')
        if not re.fullmatch(r'[A-Za-z0-9_.-]{2,100}', d['doc_id']):
            raise ValueError('Unsafe doc_id')
        if d['doc_id'] in seen: raise ValueError('Duplicate doc_id')
        seen.add(d['doc_id'])
        if not valid_source_url(d['source_url']): raise ValueError('Invalid documentary URL')
        # Reject undated claims; a dated primary source is needed for as-of replay.
        try: date.fromisoformat(d['published_at'])
        except Exception as e: raise ValueError('published_at must be YYYY-MM-DD') from e
        if len(d['content'])>30000: raise ValueError('Long document: please chunk before ingest')
        if 'topic_ids' in d and not isinstance(d['topic_ids'], list): raise ValueError('topic_ids must be list')
        if 'markets' in d and not isinstance(d['markets'], list): raise ValueError('markets must be list')
        documents.append(d)
    return documents


def retrieve(documents: list[dict], topic_id: str, market: str, as_of_month: str,
             question: str = '', k: int = 4) -> list[dict]:
    year,mon=map(int,as_of_month.split('-')); cutoff=f'{year:04d}-{mon:02d}-31'
    q = tokens(topic_id.replace('_',' ')+' '+question)
    results=[]
    for d in documents:
        if d['published_at']>cutoff: continue
        if d.get('topic_ids') and topic_id not in d['topic_ids']: continue
        if d.get('markets') and market not in d['markets'] and 'GLOBAL' not in d['markets']: continue
        terms = tokens(d['title']+' '+d['content'][:3000])
        overlap=len(q&terms)
        if overlap==0: continue
        score=overlap/(1+len(q))
        results.append((score,d))
    results.sort(key=lambda t:(-t[0],t[1]['doc_id']))
    return [{'doc_id':d['doc_id'],'title':d['title'],'published_at':d['published_at'],
             'source_url':d['source_url'],'excerpt':d['content'][:900],
             'retrieval_score':round(s,4)} for s,d in results[:max(1,min(10,k))]]
