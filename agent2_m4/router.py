"""SILLAGE Agent 2 (M4 inter-marchés). Routeur à monter dans l'UNIQUE FastAPI de l'équipe."""
from __future__ import annotations
import hmac
import time
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from . import engine, llm
from .settings import AS_OF_MAX, Settings

router = APIRouter(prefix='/v1/agent2', tags=['SILLAGE Agent 2 M4'])


def require_access(x_sillage_api_key: Optional[str] = Header(None)):
    cfg = Settings.from_env()
    if cfg.env in ('production', 'staging') and not cfg.api_key:
        raise HTTPException(503, 'SILLAGE_AGENT2_API_KEY est requise en staging/production')
    if cfg.api_key and not hmac.compare_digest(x_sillage_api_key or '', cfg.api_key):
        raise HTTPException(401, 'API key required')


class AnalyzeRequest(BaseModel):
    topic_id: str = Field(min_length=2, max_length=100, examples=['dubai_chocolate'])
    as_of_month: str = Field(default=AS_OF_MAX, pattern=r'^\d{4}-\d{2}$')
    question: str = Field(default='', max_length=1000)
    use_llm: bool = Field(default=False, description='True : Qwen3.5 rédige l\'analyse à partir des preuves M4')


@router.get('/health')
def health():
    cfg = Settings.from_env()
    try:
        ds = engine.dataset()
        data = {'gt150_found': True, 'topics': len(ds['topics']), 'last_month': ds['max_month'],
                'sha256_check': ds['sha_status']}
    except FileNotFoundError as exc:
        data = {'gt150_found': False, 'error': str(exc)}
    return {'status': 'ok' if data.get('gt150_found') else 'degraded', 'service': 'SILLAGE_AGENT2_M4',
            'schema_version': engine.SCHEMA_VERSION, **data,
            'qwen': {'provider': cfg.qwen_provider, 'model': cfg.qwen_model},
            'causality_claimed': False, 'human_decision_required': True}


@router.post('/analyze', dependencies=[Depends(require_access)])
def analyze(q: AnalyzeRequest):
    t0 = time.time()
    try:
        result = engine.analyze(q.topic_id, q.as_of_month)
    except KeyError:
        raise HTTPException(404, f'topic_id inconnu dans GT150 : {q.topic_id}')
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(503, str(exc))
    result['analysis'] = (llm.explain(result, q.question) if q.use_llm
                          else {'llm_used': False, 'text': llm.deterministic(result), 'reason': 'use_llm=false'})
    result['compute_seconds'] = round(time.time() - t0, 2)
    return result
