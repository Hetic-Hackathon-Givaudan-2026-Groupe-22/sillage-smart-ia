"""APIRouter M5 pour l'unique FastAPI SILLAGE (aucune app FastAPI ici)."""
from __future__ import annotations
from datetime import datetime,timezone
import hmac,os,hashlib,json
from pathlib import Path
from fastapi import APIRouter,Depends,Header,HTTPException
from .contracts import ReportRequest
from .retrieval import load_index
from .hybrid import retrieve
from .llm_qwen import generate
from .gt_context import get_gt_context
from .multilingual_search import find_concept
from .catalog_search import search_catalog
from .structured_summary import summarize
from .api_provenance import sanitize_evidence, provenance_report
from .answer_verification import verify_answer_dates

router=APIRouter(prefix='/v1/agent3',tags=['SILLAGE Agent 3 - M5 RAG Qwen 3.5'])


def index_path():
    return Path(os.getenv('SILLAGE_M5_INDEX','agent3_m5/data/index.jsonl'))


def require_access(x_sillage_api_key:str|None=Header(default=None)):
    env=os.getenv('SILLAGE_ENV','development').lower()
    key=os.getenv('SILLAGE_SHARED_API_KEY','')
    if env in ('staging','production') and not key:
        raise HTTPException(503,'SILLAGE_SHARED_API_KEY missing')
    if key and not hmac.compare_digest(x_sillage_api_key or '',key):
        raise HTTPException(401,'API key required')


def guarded_context(payload,topic,asof,kind):
    if payload is None:return None
    if len(str(payload))>60000:raise HTTPException(422,f'{kind} payload too large')
    if payload.get('topic_id') and payload['topic_id']!=topic:
        raise HTTPException(422,f'{kind} topic mismatch')
    if payload.get('as_of_month') and payload['as_of_month']>asof:
        raise HTTPException(422,f'{kind} contains later as_of_month')
    return payload



@router.get('/trends/{topic_id}', dependencies=[Depends(require_access)])
def trends_context(
    topic_id: str,
    markets: str = "FR,JP",
    as_of_month: str = "2026-10"
):
    """Consultation des observations GT150 sans génération LLM."""
    import re

    if not re.fullmatch(r"20[0-9]{2}-(0[1-9]|1[0-2])", as_of_month):
        raise HTTPException(422, "as_of_month invalide")

    from pipeline_daily import releases
    if as_of_month > releases.FROZEN_AS_OF and as_of_month not in releases.available():
        raise HTTPException(422, f"Aucune release de données validée pour {as_of_month}")

    selected = [
        m.strip().upper()
        for m in markets.split(",")
        if m.strip()
    ]

    if not selected or any(
        not re.fullmatch(r"[A-Z]{2}", m)
        for m in selected
    ):
        raise HTTPException(422, "markets invalide")

    try:
        result = get_gt_context(
            topic_id,
            selected,
            as_of_month
        )
    except FileNotFoundError:
        raise HTTPException(503, "Dataset GT150 indisponible")

    if result["status"] == "NO_MATCH":
        raise HTTPException(404, "Aucune série GT150 correspondante")

    return result



@router.get('/candidates/{topic_id}',
    dependencies=[Depends(require_access)])
def candidate_evidence(topic_id: str, limit: int = 5):
    """Sources reelles exploratoires, non validees pour le RAG."""
    if len(topic_id) < 2 or len(topic_id) > 100:
        raise HTTPException(422, 'topic_id invalide')
    if limit < 1 or limit > 20:
        raise HTTPException(422, 'limit doit etre entre 1 et 20')
    try:
        return find_concept(topic_id, limit=limit)
    except FileNotFoundError:
        raise HTTPException(503, 'Corpus exploratoire absent')


@router.get('/catalog/{topic_id}',
    dependencies=[Depends(require_access)])
def catalog(topic_id: str, limit: int = 10):
    """Catalogue réel OFF/CAA. Candidats non approuvés."""
    try:
        return search_catalog(topic_id, limit)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except FileNotFoundError:
        raise HTTPException(503, "Catalogue SQLite absent")


@router.get('/health')
def health():
    idx=load_index(index_path())
    manifest_path=Path(os.getenv('SILLAGE_M5_VECTOR_MANIFEST','agent3_m5/data/vector_manifest.json'))
    vector_ready=False
    if idx and manifest_path.is_file() and index_path().is_file():
        try:
            vm=json.loads(manifest_path.read_text(encoding='utf-8'))
            vector_ready=(vm.get('source_sha256')==hashlib.sha256(index_path().read_bytes()).hexdigest()
                          and vm.get('embedding_model')==os.getenv('SILLAGE_EMBED_MODEL','nomic-embed-text'))
        except (ValueError,OSError):pass
    return {'service':'SILLAGE_AGENT3_M5','index_exists':index_path().exists(),
        'n_chunks':len(idx),'rag_ready':bool(idx),'vector_manifest_ready':vector_ready,
        'qwen_provider':os.getenv('SILLAGE_QWEN_PROVIDER','disabled'),
        'retrieval_requested':os.getenv('SILLAGE_M5_RETRIEVAL','lexical'),
        'one_fastapi_router':True}


@router.post('/report',dependencies=[Depends(require_access)])
def report(q:ReportRequest):
    a1=guarded_context(q.agent1_payload,q.topic_id,q.as_of_month,'Agent 1')
    a2=guarded_context(q.agent2_payload,q.topic_id,q.as_of_month,'Agent 2')
    gt_context=get_gt_context(q.topic_id,q.markets,q.as_of_month)
    # Ne pas injecter implicitement des sorties ML périmées comme faits actuels.
    idx=load_index(index_path())
    try:
        references,retrieval_method=retrieve(idx,q.question,q.topic_id,q.markets,q.as_of_month,
            top_k=q.top_k,strict_historical=q.strict_historical)
    except RuntimeError as e:
        raise HTTPException(503,'Index vectoriel non disponible : verifier preflight / index Ollama') from e
    references = sanitize_evidence(references)
    base={'schema_version':'sillage_agent3_m5_rag_v0_1',
        'topic_id':q.topic_id,'as_of_month':q.as_of_month,'markets':q.markets,
        'question':q.question,'retrieved_evidence':references,
        'retrieval_method':retrieval_method,
        'agent1_supplied':a1 is not None,'agent2_supplied':a2 is not None,
        'human_decision_required':True,
        'no_sales_or_causal_claims':True,
        'created_utc':datetime.now(timezone.utc).isoformat()}
    base['google_trends_context']=gt_context

    # Catalogue reel : acces exploratoire, pas une preuve RAG.
    try:
        base['catalog_context']=search_catalog(q.topic_id, limit=5)
    except FileNotFoundError:
        base['catalog_context']={
            'status':'CATALOG_UNAVAILABLE',
            'results':[]
        }

    base['provenance_audit']=provenance_report(references)
    base['structured_summary']=summarize(q.topic_id,gt_context,base['catalog_context'])
    if not references:
        return {**base,'status':'NO_VERIFIABLE_DOCUMENT','answer':None,'citations':[],
            'llm':{'status':'NOT_CALLED_NO_EVIDENCE'},
            'limitations':['Aucune preuve documentaire adaptée et vérifiable dans l’index. Ne pas inventer de citations.']}
    if not q.use_llm:
        return {**base,'status':'RETRIEVAL_ONLY','answer':None,'citations':references,
            'llm':{'status':'DISABLED_BY_REQUEST'},
            'limitations':['Les références sont des passages retrouvés, pas encore une synthèse LLM validée.']}
    try:out=generate(q.question,references,a1,a2,gt_context=gt_context)
    except Exception as e:
        # Limite ce qui est renvoyé en HTTP : pas de secrets, URLs API ou détails de configuration.
        raise HTTPException(503,'Qwen provider unavailable or not authorized') from e
    refs=set(out.get('citation_ids',[]))
    citations=[x for x in references if x['chunk_id'] in refs]
    citation_audit=provenance_report(citations)
    # Une citation existante ne garantit pas la fidélité des dates.
    if out.get('status') == 'LLM_ANSWER_WITH_SOURCE_IDS':
        date_check = verify_answer_dates(
            out.get('answer'), citations
        )
        if not date_check['valid']:
            safe_llm = {
                'status': 'LLM_UNSUPPORTED_DATES',
                'answer': None,
                'citation_ids': [],
                'date_verification': date_check
            }
            return {
                **base,
                'status': 'LLM_RESPONSE_NOT_VERIFIED',
                'answer': None,
                'citations': [],
                'llm': safe_llm,
                'limitations': [
                    'Dates de la réponse non étayées par les passages cités.',
                    'Réponse bloquée avant publication.'
                ]
            }
    status='ANSWER_WITH_CITATIONS' if out.get('status')=='LLM_ANSWER_WITH_SOURCE_IDS' else 'LLM_RESPONSE_NOT_VERIFIED'
    return {**base,'status':status,'answer':out.get('answer'),'citations':citations,
        'citation_provenance_audit':citation_audit,
        'llm':out,'limitations':[
            'La citation confirme un passage récupéré, pas automatiquement toutes les affirmations de la réponse.',
            'Prévisions Google Trends non équivalentes à ventes ou causalité; arbitrage humain.',
            'Les données documentaires appartiennent à leur source, respecter les droits.'
        ]}
