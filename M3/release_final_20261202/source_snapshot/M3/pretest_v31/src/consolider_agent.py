#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""M3 V3.1 decision-support contract: NO model fitting, NO TEST access.

Consolidates V2 + V3 observations into one RAG-facing decision, while retaining
all original predictions and evidence unchanged under model_history.
"""
from __future__ import annotations
import argparse, csv, hashlib, json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

FINAL_STATES={
    'ABSTENTION_QUALITE', 'REVUE_M2_NON_VALIDEE', 'REVUE_INCERTITUDE',
    'REVUE_MODELES_CONTRADICTOIRES', 'MAINTIEN_RELATIF_PROBABLE_6M',
    'RISQUE_ESSOUFFLEMENT_A_VERIFIER',
}
V2_POS='PERSISTANCE_PROBABLE'
V2_NEG='ESSOUFFLEMENT_PROBABLE'
V3_POS='PERSISTANCE_PROBABLE'
V3_NEG='ESSOUFFLEMENT_PROBABLE'
M2_OK='CLASSIFICATION_EXPLOITABLE_SOUS_RESERVE_VALIDATION_METIER'

def sha256(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda: f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def check(cond,why):
    if not cond: raise ValueError(why)

def six_month_rule(monthly,threshold):
    check(len(monthly)==6,'Six-month trajectory must have exactly six values')
    flags=[float(v['index'])>=float(threshold) for v in monthly]
    return sum(flags)>=4 and any(flags[-2:])

def consolidate(row):
    v3=row['m3_persistence_v3'];m2=row.get('m2_context') or {}
    v2=str(row['decision_6_months']);raw=str(v3['decision_6m_raw_statistical_model'])
    accepted={'ABSTENTION_QUALITE','REVUE_INCERTITUDE',V3_POS,V3_NEG}
    check(raw in accepted,'Unrecognized V3 raw status')
    check(str(row['as_of_month'])==str(v3['observation_latest_month']),'As-of mismatch')
    check(str(row['evidence'][0]['source_gt_sha256'])==str(v3['source_gt_sha256']),'GT provenance mismatch')
    check(v3['confidence_calibrated'] is False,'Score must NOT be advertised as calibrated')
    evidence=row['evidence']
    check(isinstance(evidence,list) and len(evidence)>0,'No observed evidence')
    check(str(row['forecast_target'])=='relative_google_search_interest_not_sales','Unexpected metric')

    traj=row['trajectory_exploratory_v2']
    trajectory_rule=six_month_rule(traj,row['threshold_reference_index'])
    declared=bool(row['predicted_six_month_rule_by_trajectory'])
    check(trajectory_rule==declared,'V2 trajectory-rule inconsistency')
    warn=[]
    if v2==V2_POS and not trajectory_rule:
        warn.append('V2_CLASSIFIER_VS_V2_TRAJECTORY')
    if v2==V2_NEG and trajectory_rule:
        warn.append('V2_CLASSIFIER_VS_V2_TRAJECTORY')
    if (v2==V2_POS and raw==V3_NEG) or (v2==V2_NEG and raw==V3_POS):
        warn.append('V2_V3_OPPOSED_CLASSIFICATIONS')
    if v2=='REVUE_INCERTITUDE' and raw in (V3_POS,V3_NEG):
        warn.append('V2_UNCERTAIN_V3_DIRECTIONAL')
    if (v2 in (V2_POS,V2_NEG)) and raw=='REVUE_INCERTITUDE':
        warn.append('V2_DIRECTIONAL_V3_UNCERTAIN')
    forecast_v1=float(row['forecasts_main_v1']['M_plus_6']['index'])
    forecast_v2=float(traj[-1]['index'])
    discrepancy=abs(forecast_v1-forecast_v2)
    if discrepancy>=10:warn.append('V1_V2_M6_DISAGREEMENT_GE10_INDEX_PTS_DIAGNOSTIC_ONLY')
    # This gate adds no new fitted thresholds. Evidence/QA and explicit model
    # disagreement override any directional statement.
    if not bool(v3['quality_gate_24_months']) or raw=='ABSTENTION_QUALITE':
        status='ABSTENTION_QUALITE'
    elif str(m2.get('operational_gate'))!=M2_OK:
        status='REVUE_M2_NON_VALIDEE'
    elif 'V2_V3_OPPOSED_CLASSIFICATIONS' in warn:
        status='REVUE_MODELES_CONTRADICTOIRES'
    elif raw==V3_POS:
        status='MAINTIEN_RELATIF_PROBABLE_6M'
    elif raw==V3_NEG:
        status='RISQUE_ESSOUFFLEMENT_A_VERIFIER'
    else:
        status='REVUE_INCERTITUDE'
    check(status in FINAL_STATES,'Invalid final status')
    language={
        'MAINTIEN_RELATIF_PROBABLE_6M':'Les signaux disponibles favorisent le maintien relatif de l’intérêt de recherche sur un horizon de six mois, sans garantie de durée ni de succès commercial.',
        'RISQUE_ESSOUFFLEMENT_A_VERIFIER':'Le modèle signale un risque d’essoufflement de l’intérêt de recherche sur six mois. Une vérification humaine et documentaire est nécessaire.',
        'ABSTENTION_QUALITE':'Le signal observé est insuffisant pour proposer une conclusion de persistance.',
        'REVUE_M2_NON_VALIDEE':'La classification M2 requiert une revue ; aucune conclusion de persistance ne doit être présentée comme décision métier.',
        'REVUE_MODELES_CONTRADICTOIRES':'Les modèles V2 et V3 annoncent des évolutions opposées ; revue humaine requise.',
        'REVUE_INCERTITUDE':'La persistance reste incertaine ; une analyse complémentaire est nécessaire.'}
    observed=evidence[0]
    return {
        'schema_version':'sillage_agent_decision_support_v31_20261202',
        'topic_id':str(row['topic_id']),'country_iso2':str(row['country_iso2']),
        'as_of_month':str(row['as_of_month']), 'forecast_horizon_months':6,
        'decision_final':status,'decision_type':'AIDE_A_LA_DECISION_HUMAINE',
        'decision_taken_by_model':False,'human_decision_required':True,
        'review_required_before_business_action':True,
        'additional_model_review_required':status!='MAINTIEN_RELATIF_PROBABLE_6M',
        'rag_sentence_fr':language[status],
        'metric':'INTERET_RELATIF_RECHERCHE_GOOGLE_TRENDS_0_100',
        'commercial_durability_claim':False,'duration_exact_months_known':False,
        'score_v3_uncalibrated':v3['score_not_calibrated'],
        'score_is_calibrated':False,
        'warnings':sorted(set(warn)),
        'diagnostic_v1_vs_v2_m_plus_6_abs_index_points':round(discrepancy,4),
        'v2_trajectory_rule_computed':trajectory_rule,
        'provenance':{'gt150_sha256':v3['source_gt_sha256'],
                      'm2_model_sha256':m2.get('model_sha256'),
                      'v3_model_sha256':v3['model_sha256'],
                      'gt_normalization_scope':observed.get('normalization_scope_id'),
                      'observed_source_url':observed.get('source_url'),
                      'last_observation_month':observed.get('last_observed_month')},
        'documentary_rag':{'status':'NOT_YET_RETRIEVED',
                           'retrieved_documents':[],
                           'documentary_evidence_must_be_verified_separately':True,
                           'no_documentary_evidence_inferred_from_model':True},
        'model_history':{'m1':row.get('m1_context'), 'm2':m2,
                         'v2_status':v2,'v2_trajectory_rule':trajectory_rule,
                         'v2_experimental_trajectory_duration_censored_at_6_NOT_REAL_TREND_LIFESPAN':row.get('predicted_duration_months_censored_at_6'),
                         'v3_raw_status':raw,'v3_secure_status':v3.get('decision_agent_secure'),
                         'cnn_v1_forecasts':row['forecasts_main_v1'],
                         'cnn_v2_exploratory_trajectory':traj},
        'human_review_guide':[
            'Vérifier la qualité, les ambiguïtés et les écarts entre prévisions.',
            'Consulter des sources documentaires datées et vérifiables via le RAG.',
            'Examiner la réalité du marché, les ventes et les contraintes produit si disponibles.',
            'La décision commerciale reste à une personne responsable.'
        ],
        'prohibited_inferences':['durée exacte de la tendance','certitude commerciale',
                                 'prévision de chiffre d’affaires','probabilité calibrée',
                                 'causalité ou justification documentaire non retrouvée']
    }

def run(args):
    check(args.payloads.is_file(),'Missing V3 agent payloads')
    check(args.manifest.is_file(),'Missing V3 run manifest')
    check(not args.out.exists(),f'OUTPUT EXISTS; refusal to overwrite: {args.out}')
    data=json.loads(args.payloads.read_text(encoding='utf-8'))
    mf=json.loads(args.manifest.read_text(encoding='utf-8'))
    check(isinstance(data,list) and data,'Empty/invalid V3 agent payload')
    check(mf['status']=='M3_V3_AGENT_REAL_DATA_INFERENCE_NO_REFIT','Unexpected V3 source manifest')
    check(mf.get('test_opened') is False and mf.get('m2_refit') is False and mf.get('v1_v2_refit') is False and mf.get('v3_refit') is False,'Training / TEST guard failed')
    check(mf['n_output_rows']==len(data),'Manifest row-count mismatch')
    keys=set();out=[]
    for r in data:
        key=(r['topic_id'],r['country_iso2'],r['as_of_month'])
        check(key not in keys,'Duplicate topic/country/as-of')
        keys.add(key)
        check(r['m3_persistence_v3']['source_gt_sha256']==mf['source_hashes']['gt150'],'GT150 manifest mismatch')
        check(r['m3_persistence_v3']['model_sha256']==mf['source_hashes']['v3_model'],'V3 manifest hash mismatch')
        out.append(consolidate(r))
    args.out.mkdir(parents=True,exist_ok=False)
    (args.out/'agent_decision_support_v31.json').write_text(json.dumps(out,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')
    cols=['topic_id','country_iso2','as_of_month','decision_final','review_required_before_business_action','additional_model_review_required','warnings','diagnostic_v1_vs_v2_m_plus_6_abs_index_points','v2_trajectory_rule_computed']
    with (args.out/'agent_summary_v31.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=cols);w.writeheader()
        for r in out:
            x={k:r[k] for k in cols};x['warnings']='|'.join(x['warnings']);w.writerow(x)
    events=[{'topic_id':r['topic_id'],'country_iso2':r['country_iso2'],
             'decision_final':r['decision_final'],'warning':w,
             'severity':'EXPLICATIVE_NECESSAIRE' if w=='V2_CLASSIFIER_VS_V2_TRAJECTORY' else 'DIAGNOSTIC'}
            for r in out for w in r['warnings']]
    with (args.out/'audit_contradictions_v31.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['topic_id','country_iso2','decision_final','warning','severity']);w.writeheader();w.writerows(events)
    counts=Counter(r['decision_final'] for r in out)
    manifest={'status':'M3_V31_ADVISORY_CONTRACT_BUILT_NO_MODEL_REFIT_NO_TEST',
              'created_utc':datetime.now(timezone.utc).isoformat(),
              'n_rows':len(out),'decisions':dict(counts),
              'n_warnings':len(events),'n_rows_with_warnings':sum(bool(r['warnings']) for r in out),
              'source_hashes':{'payload_v3':sha256(args.payloads),'run_manifest_v3':sha256(args.manifest),
                               **mf['source_hashes']},
              'test_opened':False,'no_refit':True,'commercial_decision_human_only':True,
              'ready_for_independent_final_test':False,
              'blocking_items':['Formal frozen scope/model/decision rules and expert approval',
                                'Prospective Google Trends normalization / as-of export limitation',
                                'Independent TEST23 evaluation not yet performed',
                                'Documentary RAG retrieval and citation verification not yet implemented']}
    (args.out/'manifest_pretest_v31.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(manifest,ensure_ascii=False,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--payloads',type=Path,required=True)
    p.add_argument('--manifest',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    run(p.parse_args())
