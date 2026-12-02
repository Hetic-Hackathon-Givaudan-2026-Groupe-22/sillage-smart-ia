"""Recherche lexicale BM25 de base, traçable et sans dépendance de modèle embedding.
Ce retrieval n'est pas encore validé par des annotateurs métier.
"""
from __future__ import annotations
from collections import Counter
from datetime import date
import json, math, re, unicodedata
from pathlib import Path


def terms(text):
    s=unicodedata.normalize('NFKD',str(text).casefold())
    s=''.join(c for c in s if not unicodedata.combining(c))
    words=re.findall(r'[^\W_]+',s,flags=re.UNICODE)
    out=[w for w in words if len(w)>1]
    # bigrammes pour chaînes CJK non segmentées
    for w in words:
        if re.search(r'[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]',w):
            out.extend(w[i:i+2] for i in range(len(w)-1))
    return out


def load_index(path:Path):
    if not path.exists():return []
    docs=[]
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if line.strip():docs.append(json.loads(line))
    return docs


def cutoff_end(as_of):
    y,m=map(int,as_of.split('-'))
    if not 1<=m<=12:raise ValueError('invalid as_of_month')
    return f'{y:04d}-{m:02d}-31'


def search(index,question,topic_id,markets,as_of_month,top_k=5,strict_historical=True):
    cutoff=cutoff_end(as_of_month)
    selected=[]
    for d in index:
        if d['published_at']>cutoff:continue
        if strict_historical and d['available_at']>cutoff:continue
        if d.get('topic_ids') and topic_id not in d['topic_ids']:continue
        if markets and d.get('markets') and not set(markets).intersection(d['markets']):continue
        selected.append(d)
    if not selected:return []
    q=terms(question+' '+topic_id.replace('_',' '))
    if not q:return []
    counts=[Counter(terms(d['text']+' '+d.get('title',''))) for d in selected]
    avgdl=max(1,sum(sum(c.values()) for c in counts)/len(counts))
    df=Counter(t for c in counts for t in c)
    scores=[]
    for d,c in zip(selected,counts):
        dl=sum(c.values());score=0.0
        for term in set(q):
            tf=c.get(term,0)
            if not tf:continue
            idf=math.log(1+(len(selected)-df[term]+.5)/(df[term]+.5))
            score+=idf*tf*2.2/(tf+1.2*(.25+.75*dl/avgdl))
        if score<=0:continue
        scores.append((score,d))
    scores.sort(key=lambda t:(-t[0],t[1]['chunk_id']))
    result=[]
    for score,d in scores[:top_k]:
        result.append({'chunk_id':d['chunk_id'],'doc_id':d['doc_id'], 'title':d['title'],
            'published_at':d['published_at'],'available_at':d['available_at'],
            'source_url':d['source_url'],'source_type':d['source_type'],
            'markets':d.get('markets',[]),'topic_ids':d.get('topic_ids',[]),
            'page':d.get('page'),'score':round(score,6),
            'excerpt':d['text'][:1100],'rights_status':d['rights_status']})
    return result
