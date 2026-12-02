#!/usr/bin/env python3
"""SILLAGE M2 V4 - tests INDIVIDUELS sur les 23 concepts TEST.

mode data  : diagnostics aveugles de la qualite du signal, sans prediction ni label.
mode stress: robustesse du modele deja entraine, sans reutilisation des labels.
Les diagnostics ne sont JAMAIS une accuracy de classification metier.
Aucun artefact de TRAIN n'est modifie. Ne jamais exposer stress aux annotateurs.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import sys
from datetime import datetime, timezone
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'validation_independante/lot_test_23_v1/series_test_sans_predictions.csv'
EXPECTED = 23
MONTHS = 94
MARKETS = {'AE','FR','JP','KR','US'}


def shasum(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for c in iter(lambda: f.read(1024*1024), b''):h.update(c)
    return h.hexdigest()


def read_raw():
    if not RAW.is_file():raise FileNotFoundError(RAW)
    d=pd.read_csv(RAW,low_memory=False)
    needed={'topic_id','country_iso2','period_start','value'}
    if set(d.columns)!=needed:
        raise ValueError(f'CSV aveugle attendu avec ces 4 colonnes, obtenu : {sorted(d.columns)}')
    d['period_start']=pd.to_datetime(d.period_start,errors='raise')
    if d[['topic_id','country_iso2','period_start']].duplicated().any():raise ValueError('Doublon topic/pays/mois')
    if d[['topic_id','country_iso2','period_start','value']].isna().any().any():raise ValueError('Valeur manquante')
    if not pd.to_numeric(d.value,errors='raise').between(0,100).all():raise ValueError('Indice hors 0..100')
    if not d.period_start.dt.day.eq(1).all():raise ValueError('Dates non mensuelles')
    if set(d.country_iso2)-MARKETS:raise ValueError(f'Pays inattendus: {set(d.country_iso2)-MARKETS}')
    if d.topic_id.nunique()!=EXPECTED or len(d)!=10058:raise ValueError('Cardinalite du lot TEST modifiee')
    for (topic,market),g in d.groupby(['topic_id','country_iso2']):
        dates=g.period_start.sort_values()
        expected=pd.date_range(dates.min(),dates.max(),freq='MS')
        if len(dates)!=MONTHS or not np.array_equal(dates.to_numpy(),expected.to_numpy()):
            raise ValueError(f'Serie non consecutive, moins de 94 mois: {topic} {market}')
    return d.sort_values(['topic_id','country_iso2','period_start']).reset_index(drop=True)


def metrics(d):
    markets=[]
    for (topic,country),g in d.groupby(['topic_id','country_iso2'],sort=True):
        x=g.value.to_numpy(dtype=float); prior=float(x[-24:-12].mean());recent=float(x[-12:].mean());
        early=float(x[:12].mean()); last3=float(x[-3:].mean());zeros=float((x==0).mean())
        r={
            'topic_id':topic,'country_iso2':country,'n_months':len(x),
            'zeros_pct':round(100*zeros,2),'recent12_zeros_pct':round(100*float((x[-12:]==0).mean()),2),
            'early12_mean':round(early,3),'previous12_mean':round(prior,3),
            'recent12_mean':round(recent,3),'last3_mean':round(last3,3),
            'recent12_vs_previous12_safe_ratio':round(recent/max(prior,5.),3),
            'peak_period':g.period_start.iloc[int(x.argmax())].strftime('%Y-%m'),
            'recent_low_signal':bool(recent<5. or (x[-12:]==0).mean()>=.75),
            'observed_growth':bool(recent>=5 and recent/max(prior,5.)>=1.25),
            'observed_decline':bool(prior>=5 and recent/max(prior,5.)<=.75),
        }
        markets.append(r)
    m=pd.DataFrame(markets)
    concepts=[]
    for topic,g in m.groupby('topic_id',sort=True):
        raw=d[d.topic_id==topic]
        nz=int(g.recent_low_signal.sum())
        nup=int(g.observed_growth.sum()); ndown=int(g.observed_decline.sum())
        zeros=float((raw.value==0).mean()); n=len(g)
        low= (zeros>=.65) or (n<3) or (float(g.recent12_mean.median())<5)
        caution=(zeros>=.35) or (nz>0) or (nup>0 and ndown>0)
        data_gate='BLOQUE_SIGNAL' if low else ('REVUE_QUALITE' if caution else 'SIGNAL_ANALYSABLE')
        msg=[]
        if zeros>=.35:msg.append('forte proportion de zeros')
        if nz:msg.append(f'{nz} pays au signal recent faible')
        if n<3:msg.append('moins de 3 pays')
        if nup and ndown:msg.append('trajectoires opposees selon pays')
        if nup>=max(2,int(np.ceil(.6*n))):msg.append('hausse recente observee dans plusieurs pays')
        if ndown>=max(2,int(np.ceil(.6*n))):msg.append('baisse recente observee dans plusieurs pays')
        if not msg:msg.append('signaux recents descriptifs; ne prouve pas la durabilite')
        concepts.append({
            'topic_id':topic,'n_countries':n,'n_observations':len(raw),
            'markets':','.join(sorted(g.country_iso2)),
            'zeros_pct':round(100*zeros,2),
            'median_recent12_mean':round(float(g.recent12_mean.median()),3),
            'median_previous12_mean':round(float(g.previous12_mean.median()),3),
            'median_recent_ratio':round(float(g.recent12_vs_previous12_safe_ratio.median()),3),
            'n_markets_growth':nup,'n_markets_decline':ndown,
            'n_markets_low_recent_signal':nz,
            'qa_signal':data_gate,
            'observation_individuelle':' ; '.join(msg),
            'reference_metier_validee':False,
            'metric_classification_independante':None,
        })
    return m,pd.DataFrame(concepts)


def write_outputs(out:Path,files:dict[str,pd.DataFrame],info:dict):
    if out.exists():raise FileExistsError(f'Refus ecrasement: {out}')
    out.mkdir(parents=True,exist_ok=False)
    for name,frame in files.items():frame.to_csv(out/name,index=False,encoding='utf-8-sig')
    (out/'manifest.json').write_text(json.dumps(info,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    return out


def data_mode(args):
    d=read_raw(); markets,concepts=metrics(d)
    out=ROOT/'audits_individuels'/args.out_id
    q=concepts.qa_signal.value_counts().to_dict()
    info={'operation':'AUDIT_AVEUGLE_OBSERVATIONS','source_sha256':shasum(RAW),
          'date_utc':datetime.now(timezone.utc).isoformat(),
          'n_topics':len(concepts),'n_markets':len(markets),'n_rows':len(d),
          'data_qa_counts':q,'labels_read':False,'model_read':False,
          'independent_accuracy':None,
          'interpretation':'Evaluation de qualite des signaux, PAS validation de la justesse buzz/tendance.'}
    write_outputs(out,{'23_concepts_diagnostic.csv':concepts,'107_series_pays_diagnostic.csv':markets},info)
    print(json.dumps({'status':'AUDIT_23_DATA_OK','output':str(out),'n_topics':len(concepts),
        'signals':q,'no_labels':True,'no_model':True},indent=2,ensure_ascii=False))


def stress_mode(args):
    # Les fichiers ci-dessous sont STRICTEMENT internes; jamais utilises pour annoter.
    sys.path.insert(0,str(ROOT))
    from src.m2_model import normalize_input,extract_features,FEATURE_COLUMNS
    import joblib
    run=ROOT/'runs'/args.run_id
    artifact=run/'01_train/modele_entraine.joblib'
    predictions=run/'02_test/predictions_test_sans_labels.csv'
    if not artifact.is_file() or not predictions.is_file():
        raise FileNotFoundError('Il faut avoir termine run_m2_v4.py all et conserver son artefact')
    # joblib est une deserialisation de confiance : ne pas accepter de fichier tiers.
    obj=joblib.load(artifact)
    if obj.get('version')!='M2_V4_VIERGE_PUIS_ENTRAINE' or obj.get('feature_columns')!=FEATURE_COLUMNS:
        raise ValueError('Modele/version des caracteristiques non conforme')
    if len(obj.get('trained_topic_ids',[]))!=94:raise ValueError('Entrainement inattendu')
    model=obj['model']
    d=read_raw(); topics=set(d.topic_id)
    if topics.intersection(obj['trained_topic_ids']):raise AssertionError('FUITE: topic TRAIN dans TEST')
    d2=d.assign(period_start=d.period_start.dt.strftime('%Y-%m-%d'))

    def do_predict(frame):
        norm=normalize_input(frame)
        features,audit=extract_features(norm)
        pred=model.predict(features)
        return pred.set_index('topic_id')

    base=do_predict(d2)
    if set(base.index)!=topics:raise AssertionError('Concept non predit')
    stored=pd.read_csv(predictions).set_index('topic_id').sort_index()
    if set(stored.index)!=topics:raise AssertionError('Predictions stockees incompatibles')
    agreement=(base.classification.sort_index()==stored.classification.sort_index()).all()
    score_agreement=np.allclose(base.score_orientation_non_calibre.sort_index(),stored.score_orientation_non_calibre.sort_index(),atol=1e-6)
    if not agreement or not score_agreement:raise AssertionError('Reproduction des predictions stockees impossible')

    # Invariance aux permutations des lignes: exigence NON NEGOCIABLE.
    shuffled=d2.sample(frac=1,random_state=42)
    order_pred=do_predict(shuffled)
    if not base.classification.sort_index().equals(order_pred.classification.sort_index()):
        raise AssertionError('ERREUR DE REPRODUCTIBILITE: dependance de l ordre des lignes')
    if not np.allclose(base.score_orientation_non_calibre.sort_index(),order_pred.score_orientation_non_calibre.sort_index(),atol=1e-6):
        raise AssertionError('Score sensible a l ordre des lignes')

    cases={t:[] for t in sorted(topics)}
    # Retrait d'un pays, mais sans refit: mesure robuste / perturbation des entrees.
    for market in sorted(MARKETS):
        altered=d2[d2.country_iso2!=market]
        result=do_predict(altered)
        for t in topics:
            if t not in result.index:continue
            cases[t].append({'test':'sans_pays_'+market,'class_flip':bool(result.loc[t,'classification']!=base.loc[t,'classification']),
                             'delta_score':round(float(result.loc[t,'score_orientation_non_calibre']-base.loc[t,'score_orientation_non_calibre']),6)})
    # Test d'incertitude sur la mesure, non simulateur de future popularite.
    for factor in [.90,1.10]:
        alt=d2.copy();alt['value']=np.clip(np.rint(alt.value.astype(float)*factor),0,100)
        result=do_predict(alt)
        for t in topics:
            cases[t].append({'test':f'signal_multiplie_par_{factor}','class_flip':bool(result.loc[t,'classification']!=base.loc[t,'classification']),
                             'delta_score':round(float(result.loc[t,'score_orientation_non_calibre']-base.loc[t,'score_orientation_non_calibre']),6)})
    # SENSIBILITE 3 derniers mois, PAS backtest temporel (modele entraine jusqu'a 2026-10)
    date_stop=d2.period_start.max()
    last3=d2[d2.period_start < (pd.Timestamp(date_stop)-pd.DateOffset(months=2)).strftime('%Y-%m-%d')]
    # dernier mois 2026-10 -> conserver jusqu'a 2026-07 inclus
    result=do_predict(last3)
    for t in topics:
        cases[t].append({'test':'sans_3_derniers_mois_sensibilite_NON_backtest',
            'class_flip':bool(result.loc[t,'classification']!=base.loc[t,'classification']),
            'delta_score':round(float(result.loc[t,'score_orientation_non_calibre']-base.loc[t,'score_orientation_non_calibre']),6)})

    detail=[]
    for t,cs in cases.items():
        for c in cs:detail.append({'topic_id':t,**c})
    long=pd.DataFrame(detail)
    _,diag=metrics(d)
    diag=diag.set_index('topic_id')
    records=[]
    for t in sorted(topics):
        x=long[long.topic_id==t]
        n_flips=int(x.class_flip.sum()); n_market=int(x[x.test.str.startswith('sans_pays')].class_flip.sum())
        qa=diag.loc[t,'qa_signal']
        status=str(base.loc[t,'decision_status'])
        release='BLOQUE_NON_VALIDE_METIER' if qa=='BLOQUE_SIGNAL' else ('REVUE_REQUISE' if n_flips or status=='A_REVOIR' or qa!='SIGNAL_ANALYSABLE' else 'ATTENTE_VALIDATION_METIER')
        records.append({'topic_id':t,'predicted_class_interne_NON_REFERENCE':str(base.loc[t,'classification']),
            'score_non_probabiliste':float(base.loc[t,'score_orientation_non_calibre']),
            'decision_status_model':status,'qa_signal':qa,
            'n_perturbations_tested':len(x),'n_flips_total':n_flips,
            'n_flips_retrait_pays':n_market,
            'max_abs_delta_score':round(float(x.delta_score.abs().max()),6),
            'dossier_qualite_interne':release,
            'accuracy_independante':None})
    summary=pd.DataFrame(records)
    out=ROOT/'audits_individuels'/args.out_id
    info={
        'operation':'TESTS_STRESS_MODELE_FIGE_23','model_sha256':shasum(artifact),
        'test_source_sha256':shasum(RAW),'stored_predictions_sha256':shasum(predictions),
        'n_topics':len(topics),'n_perturbations':len(long),
        'n_flips':int(long.class_flip.sum()),
        'n_topics_with_flip':int(summary.n_flips_total.gt(0).sum()),
        'n_model_flagged':int(summary.decision_status_model.eq('A_REVOIR').sum()),
        'no_fit_called':True,'labels_read':False,'independent_accuracy':None,
        'warning':'Ne pas donner ces sorties aux annotateurs. Ne pas utiliser ces tests pour regler les seuils sur TEST. Le retrait des 3 mois n est PAS une validation temporelle.'
    }
    write_outputs(out,{'23_concepts_tests_modele_INTERNE.csv':summary,
                       'perturbations_par_concept_INTERNE.csv':long},info)
    print(json.dumps({'status':'AUDIT_23_STRESS_OK','output':str(out),
        'n_flips':info['n_flips'],'n_topics_with_flip':info['n_topics_with_flip'],
        'n_model_flagged':info['n_model_flagged'], 'fit':False,'independent_accuracy':None},
        ensure_ascii=False,indent=2))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=['data','stress'],help='data aveugle OU stress interne avec modele')
    p.add_argument('--run-id',default='essai_001')
    p.add_argument('--out-id',default=None)
    a=p.parse_args()
    if not a.out_id:a.out_id=('lot23_qualite_aveugle_v1' if a.mode=='data' else f'lot23_stress_{a.run_id}_v1')
    if not a.out_id.replace('_','').replace('-','').isalnum():p.error('out-id invalide')
    if a.mode=='data':data_mode(a)
    else:stress_mode(a)

if __name__=='__main__':main()
