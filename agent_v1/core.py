"""Advisory fusion: never turn uncalibrated scores into confidence probabilities."""
from __future__ import annotations
import json
from pathlib import Path
from .retrieval import load_documents, retrieve, valid_source_url

BASE=Path(__file__).resolve().parent
CASES=BASE/'data'/'operational_m3_v31_18_reels.json'
DOCUMENTS=BASE/'data'/'document_sources.jsonl'
VALID_DECISIONS={
    'ABSTENTION_QUALITE', 'REVUE_M2_NON_VALIDEE', 'REVUE_INCERTITUDE',
    'MAINTIEN_RELATIF_PROBABLE_6M', 'RISQUE_ESSOUFFLEMENT_A_VERIFIER'
}


def load_cases(path: Path=CASES):
    cases=json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(cases,list):raise ValueError('Cases must be an array')
    indexed={}
    for case in cases:
        check_case(case)
        key=(case['topic_id'],case['country_iso2'],case['as_of_month'])
        if key in indexed: raise ValueError('Duplicate case')
        indexed[key]=case
    return indexed


def check_case(case: dict):
    for k in ('topic_id','country_iso2','as_of_month','decision_final','provenance'):
        if k not in case: raise ValueError(f'Missing operational field: {k}')
    if case['decision_final'] not in VALID_DECISIONS:
        raise ValueError('Decision outside approved vocabulary')
    if not isinstance(case['provenance'],dict) or not valid_source_url(case['provenance'].get('observed_source_url','')):
        raise ValueError('Missing verifiable observed evidence URL')
    if case.get('commercial_durability_claim',False) or case.get('decision_taken_by_model',False):
        raise ValueError('Case violates human-only business decision')


def build_advice(case:dict, question:str='', top_k:int=4, docs:list[dict]|None=None) -> dict:
    check_case(case)
    docs=load_documents(DOCUMENTS) if docs is None else docs
    sources=retrieve(docs,case['topic_id'],case['country_iso2'],case['as_of_month'],question,k=top_k)
    decision=case['decision_final']
    facts=case.get('model_history',{})
    warnings=case.get('warnings',[])
    m2=facts.get('m2',{})
    # Already validated by the V3.1 gate, no second classification in RAG.
    if decision=='MAINTIEN_RELATIF_PROBABLE_6M':
        sentence='Le maintien relatif de l’intérêt de recherche sur six mois est favorisé par M3, sans garantie.'
    elif decision=='RISQUE_ESSOUFFLEMENT_A_VERIFIER':
        sentence="M3 signale un risque d'essoufflement à vérifier. Le TEST23 montre une précision insuffisante pour décider automatiquement."
    elif decision=='ABSTENTION_QUALITE':
        sentence="Signal Google Trends insuffisant pour proposer une conclusion prédictive."
    elif decision=='REVUE_M2_NON_VALIDEE':
        sentence="La classification M2 requiert une revue ; aucune conclusion métier automatique."
    else:
        sentence="M3 est incertain ; une analyse complémentaire est nécessaire."
    observed={'evidence_id':f"gt:{case['topic_id']}:{case['country_iso2']}",
              'kind':'google_trends_observed',
              'url':case['provenance']['observed_source_url'],
              'normalization_scope':case['provenance'].get('gt_normalization_scope'),
              'as_of':case['provenance'].get('last_observation_month')}
    # These are model outputs, NEVER newly discovered documentary claims.
    result={'schema_version':'sillage_agent_v1_advisory_20261202',
        'topic_id':case['topic_id'],'country_iso2':case['country_iso2'],
        'as_of_month':case['as_of_month'],'decision_final':decision,
        'analysis_deterministic':sentence,
        'm1_detection':facts.get('m1',{}),'m2_context':m2,
        'm3_forecasts':facts.get('cnn_v1_forecasts',{}),
        'm3_disagreements':warnings,
        'score_v3_uncalibrated':case.get('score_v3_uncalibrated'),
        'scores_are_calibrated':False,'target':'relative_google_search_interest_not_sales',
        'horizon_months':6,'duration_exact_months_known':False,
        'documents_retrieved':sources,'documentary_status':
           'DOCUMENTS_INGESTED_URLS_NOT_LIVE_VERIFIED' if sources else 'NO_DOCUMENTS_LOADED_OR_MATCHED',
        'observed_source':observed,
        'human_decision_required':True,'business_certified':False,
        'model_conclusion_is_commercial_recommendation':False,
        'limitations':['Google Trends normalized retrospectively',
            'Historical test proxies are not business durability labels',
            'Fade precision on independent TEST23 was 63.75%',
            'No claim of product sales or exact trend lifetime']}
    return result
