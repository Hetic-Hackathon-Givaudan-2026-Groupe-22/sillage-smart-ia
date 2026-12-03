"""One deployable SILLAGE Agent 1 router. Mount in the team's ONE FastAPI app."""
from __future__ import annotations
from datetime import datetime,timezone
import os
import hmac
import hashlib
import json
from fastapi import APIRouter,Depends,Header,HTTPException
from pydantic import BaseModel,Field
from typing import Optional
from agent_v1.core import load_cases
from .advice import explain
from agent_v1.llm import optional_llm_explanation
from .settings import Settings
from .m1_input import selected_from_csv,selected_from_events
from .models_runtime import get_frozen_runtime,runtime_status,digest
from pipeline_daily import releases

router=APIRouter(prefix='/v1/agent1',tags=['SILLAGE Agent 1 · M1 → M2 → M3'])


def require_access(x_sillage_api_key:Optional[str]=Header(None)):
    cfg=Settings.from_env()
    if cfg.env in ('production','staging') and not cfg.api_key:
        raise HTTPException(503,'SILLAGE_AGENT1_API_KEY is required for staging/production')
    if cfg.api_key and not hmac.compare_digest(x_sillage_api_key or '',cfg.api_key):
        raise HTTPException(401,'API key required')

class DemoRequest(BaseModel):
    topic_id:str=Field(min_length=2,max_length=100)
    country_iso2:str=Field(min_length=2,max_length=2)
    as_of_month:str='2026-10'
    question:str=Field(default='',max_length=1000)
    use_llm:bool=False
    top_k:int=Field(default=4,ge=1,le=10)

class RunRequest(BaseModel):
    as_of_month:str=Field(default='2026-10',pattern=r'^\d{4}-\d{2}$')
    m1_events:Optional[list[dict]]=Field(default=None,max_length=3000)
    question:str=Field(default='',max_length=1000)
    use_llm:bool=False
    top_k:int=Field(default=4,ge=1,le=10)

@router.get('/health')
def health():
    st=runtime_status(Settings.from_env())
    return {'status':'ok' if st['ready_for_dynamic_inference'] else 'degraded',
            'service':'SILLAGE_AGENT1_M1_M2_M3', 'demo_real_cases':len(load_cases()),
            **st,'test23_status':'CONSUMED_FINAL_SCORING',
            'human_decision_required':True}

@router.get('/demo/cases',dependencies=[Depends(require_access)])
def demo_cases():
    return [{'topic_id':t,'country_iso2':c,'as_of_month':d} for t,c,d in sorted(load_cases())]

@router.post('/demo/analyze',dependencies=[Depends(require_access)])
def demo_analyze(q:DemoRequest):
    data=load_cases()
    case=data.get((q.topic_id,q.country_iso2.upper(),q.as_of_month))
    if case is None:raise HTTPException(404,'No historical demonstration case; not a new inference')
    answer=explain(case,q.question,q.top_k)
    answer['execution_mode']='PRECOMPUTED_18_REAL_M1_M2_M3_CASES_NOT_DYNAMIC'
    answer['llm']=optional_llm_explanation(answer) if q.use_llm else {'llm_used':False}
    return answer

@router.post('/run',dependencies=[Depends(require_access)])
def run_full_agent(q:RunRequest):
    """New frozen inference from real M1 event records (or configured M1 detector export)."""
    if q.as_of_month not in releases.available():
        raise HTTPException(422,f'No validated data release for as_of_month={q.as_of_month}; available: {releases.available()}')
    cfg=Settings.from_env()
    if q.m1_events is None:
        if not cfg.m1_events.is_file():raise HTTPException(503,'M1 detector events CSV not present')
        try: selected=selected_from_csv(cfg.m1_events,q.as_of_month)
        except (ValueError,FileNotFoundError) as e:raise HTTPException(422,str(e))
        event_source='CONFIGURED_M1_DETECTOR_CSV'
        event_sha256=digest(cfg.m1_events)
    else:
        try:selected=selected_from_events(q.m1_events,q.as_of_month)
        except ValueError as e:raise HTTPException(422,str(e))
        event_source='M1_DETECTOR_EVENTS_IN_REQUEST'
        event_sha256=hashlib.sha256(json.dumps(q.m1_events,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    try:
        engine=get_frozen_runtime(q.as_of_month)
        report=engine.run(selected,q.as_of_month)
    except (FileNotFoundError,ImportError) as e:
        raise HTTPException(503,'Frozen runtime artifact or dependency unavailable: '+str(e))
    except (ValueError,KeyError,AttributeError) as e:
        raise HTTPException(422,'Frozen inference refused: '+str(e))
    # Use the same verified RAG contract as the historical demonstration.
    results=[]
    raw_by_key = {(x['topic_id'],x['country_iso2']):x for x in report.get('raw_payloads',[])}
    for case in report.pop('decisions'):
        d=explain(case,q.question,q.top_k)
        d['execution_mode']='FROZEN_M1_EVENTS_M2_AND_M3_REAL_INFERENCE'
        d['llm']=optional_llm_explanation(d) if q.use_llm else {'llm_used':False}
        raw = raw_by_key.get((d['topic_id'],d['country_iso2']),{})
        d['m3_v2_scores'] = {k:raw.get(k) for k in ('score_consensus_not_calibrated','score_cnn_not_calibrated','score_logistic_not_calibrated')}
        results.append(d)
    report['model_sha256'].update(v2=engine.v2manifest['selected_model_weights_sha256'], v2_logistic=engine.v2manifest['logistic_baseline_portable_json_sha256'])
    report.pop('raw_payloads',None)  # Keep raw payload only in audit process, not in HTTP responses.
    return {'schema_version':'sillage_agent1_full_runtime_v1',
            'mode':'DYNAMIC_FROZEN_INFERENCE','m1_event_source':event_source,
            'm1_event_sha256':event_sha256,
            'generated_utc':datetime.now(timezone.utc).isoformat(),
            'n_m1_topics':len(selected),'n_market_results':len(results),
            'results':results,'audit':report,'human_decision_required':True}
