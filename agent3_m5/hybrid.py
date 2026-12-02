"""Recherche hybride: BM25 avec renfort semantique local sans contourner les filtres."""
from __future__ import annotations
import os
from .retrieval import search
from .vector_store import vector_search


def retrieve(index,question,topic_id,markets,as_of_month,top_k=5,strict_historical=True):
    mode=os.getenv('SILLAGE_M5_RETRIEVAL','lexical').lower()
    if mode not in ('lexical','hybrid','vector'):
        raise ValueError('SILLAGE_M5_RETRIEVAL lexical|hybrid|vector')
    lexical=search(index,question,topic_id,markets,as_of_month,top_k=max(15,top_k*4),strict_historical=strict_historical)
    if mode=='lexical':
        return lexical[:top_k],'LEXICAL_BM25'
    try:
        vector=vector_search(index,question,topic_id,markets,as_of_month,top_k=max(15,top_k*4),strict_historical=strict_historical)
    except (RuntimeError,FileNotFoundError,ConnectionError,TimeoutError,ValueError,OSError) as exc:
        if os.getenv('SILLAGE_M5_REQUIRE_VECTOR','false').lower()=='true' or mode=='vector':
            raise RuntimeError('Vector retrieval indisponible : preflight/index/Ollama requis') from exc
        return lexical[:top_k],'HYBRID_VECTOR_UNAVAILABLE_LEXICAL_FALLBACK'
    if mode=='vector':return vector[:top_k],'CHROMA_SEMANTIC'
    # RRF entre deux listes, sans combiner des scores aux echelles incompatibles.
    merged={};scores={}
    for ranked in (lexical,vector):
        for rank,entry in enumerate(ranked,1):
            uid=entry['chunk_id'];merged[uid]=entry
            scores[uid]=scores.get(uid,0)+1/(60+rank)
    order=sorted(scores,key=lambda uid:(-scores[uid],uid))[:top_k]
    return [{**merged[uid],'score':round(scores[uid],6)} for uid in order],'HYBRID_BM25_CHROMA_RRF'
