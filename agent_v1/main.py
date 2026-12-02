"""First SILLAGE agent: 18 real M1->M2->M3 operational cases + local documentary RAG.
Run from repo root: uvicorn agent_v1.main:app --host 127.0.0.1 --port 8013
"""
from typing import Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from .core import load_cases, build_advice, check_case, DOCUMENTS
from .retrieval import load_documents
from .llm import optional_llm_explanation

app=FastAPI(title='SILLAGE - Agent 1 (M1/M2/M3 + RAG)', version='0.1.0',
    description='Decision-support prototype: no automatic business decisions')

class AnalyzeRequest(BaseModel):
    topic_id:str=Field(min_length=2,max_length=100)
    country_iso2:str=Field(min_length=2,max_length=2)
    as_of_month:str='2026-10'
    question:str=Field(default='',max_length=1000)
    top_k:int=Field(default=4,ge=1,le=10)
    use_llm:bool=False

class PipelineRequest(BaseModel):
    case:dict
    question:str=Field(default='',max_length=1000)
    top_k:int=Field(default=4,ge=1,le=10)
    use_llm:bool=False

@app.get('/health')
def health():
    try:
        cases=load_cases(); docs=load_documents(DOCUMENTS)
        return {'status':'ok','agent_mode':'prototype_on_operational_cases','n_real_cases':len(cases),
            'n_verified_documentary_items':len(docs),'test23_used_for_training':False,
            'human_decision_required':True}
    except Exception as exc:
        raise HTTPException(503,f'Data unavailable: {exc}')

@app.get('/v1/concepts')
def concepts():
    cases=load_cases()
    return [{'topic_id':t,'country_iso2':c,'as_of_month':m} for t,c,m in sorted(cases)]

@app.post('/v1/agent/analyze')
def analyze(q:AnalyzeRequest):
    cases=load_cases()
    case=cases.get((q.topic_id,q.country_iso2.upper(),q.as_of_month))
    if case is None: raise HTTPException(404,'No precomputed M3 output for this concept/market/as-of; do not fabricate one')
    result=build_advice(case,q.question,q.top_k)
    result['llm']=optional_llm_explanation(result) if q.use_llm else {'llm_used':False,'reason':'Not requested'}
    return result

@app.post('/v1/agent/from-pipeline')
def from_pipeline(q:PipelineRequest):
    try: check_case(q.case)
    except ValueError as exc: raise HTTPException(422,str(exc))
    # The caller supplies real V3.1 output; the agent does not certify external authenticity.
    result=build_advice(q.case,q.question,q.top_k)
    result['runtime_input_attestation']='UNVERIFIED_BY_AGENT; CALLER_MUST_VALIDATE_MODEL_PROVENANCE'
    result['llm']=optional_llm_explanation(result) if q.use_llm else {'llm_used':False,'reason':'Not requested'}
    return result
