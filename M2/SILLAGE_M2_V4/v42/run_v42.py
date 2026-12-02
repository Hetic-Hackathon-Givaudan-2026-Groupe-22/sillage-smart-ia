#!/usr/bin/env python3
"""SILLAGE M2 V4.2 — experience de recalage train-reel / synth-DEV.

La classification K=2 est réentraînée UNIQUEMENT sur 94 concepts réels TRAIN.
Le détecteur d'ambiguïté est entraîné sur DEV synthétique original + DEV
synthétique atténué, avec cross-validation GROUPÉE par concept d'origine.
La réserve 200 n'est JAMAIS lue, même pour vérifier ses empreintes.

Utilisation:
  py -3.12 SILLAGE_M2_V4/v42/run_v42.py develop --run-id v42_domain_001
  py -3.12 SILLAGE_M2_V4/v42/run_v42.py predict --run-id v42_domain_001 --input mon.csv --out mon_dossier
"""
from __future__ import annotations
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix, f1_score
from sklearn.model_selection import StratifiedGroupKFold

V4 = Path(__file__).resolve().parents[1]
V42 = V4 / 'v42'
RUNS = V42 / 'runs'
sys.path.insert(0, str(V4/'v41'))
import run_v41 as v41

CLEAR = 'CLASSIFICATION_EXPLOITABLE_SOUS_RESERVE_VALIDATION_METIER'


def emit_csv(p, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open('x',encoding='utf-8-sig',newline='') as f:
        data.to_csv(f,index=False)


def emit_json(p, obj):
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open('x',encoding='utf-8') as f:
        json.dump(obj,f,ensure_ascii=False,indent=2,allow_nan=False)


def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):
            h.update(chunk)
    return h.hexdigest()


def notes(indicators, model):
    features,audit=v41.extract_features(indicators)
    pred=model.predict(features)
    q=v41.ambiguity_indicators(indicators)
    merged=pred.merge(q,on='topic_id',validate='one_to_one',suffixes=('','_qa'))
    base=((v41.qa_rules(merged)!='SIGNAL_ANALYSABLE') |
         (merged.decision_status.eq('A_REVOIR') & (merged.distance_seuil_binaire<=.025)))
    merged['base_review']=base.to_numpy(bool)
    return merged


def make_attenuated(raw, real_ind, seed=20261201):
    """Simuler l'échelle faible des indices réels, PAS inventer un nouveau label.

    Transformations par concept/pays: échelle positive, faible bruit de mesure,
    seuil de détection. Les cas trop détruits sont retirés de la SUPERVISION
    du détecteur: leur label de forme n'est plus fiable après dégradation.
    """
    rng=np.random.default_rng(seed)
    x=raw[['topic_id','country_iso2','date','value']].copy()
    reference=np.sort(real_ind.median_peak_index.to_numpy(float))
    # Ciblage de l'échelle d'observation à partir des 94 TRAIN non étiquetés.
    # Uniforme par quantiles pour mieux couvrir les queues de distribution.
    topics=sorted(x.topic_id.unique())
    target={t:float(np.interp(rng.uniform(.1,.9),np.linspace(0,1,len(reference)),reference))
            for t in topics}
    # Régler l'échelle au niveau de chaque concept, pas au niveau d'un pays test.
    peaks=x.groupby(['topic_id','country_iso2']).value.max().groupby('topic_id').median().clip(lower=1)
    factors={t:np.clip(target[t]/float(peaks.loc[t]),.035,2.0) for t in topics}
    # L'atténuation ne fait jamais appel aux labels ou à la sortie du modèle.
    x['factor']=x.topic_id.map(factors)
    jitter={key:float(rng.uniform(.85,1.15)) for key in x[['topic_id','country_iso2']].itertuples(index=False,name=None)}
    x['jitter']=[jitter[z] for z in zip(x.topic_id,x.country_iso2)]
    vals=x.value.to_numpy(float)*x.factor.to_numpy(float)*x.jitter.to_numpy(float)
    vals=vals+rng.normal(0,.35,len(vals))
    # Arrondi, seuil de détection relatif à un index et non une valeur future.
    censor={t:float(rng.uniform(.25,2.0)) for t in topics}
    limits=x.topic_id.map(censor).to_numpy(float)
    vals=np.where(vals<limits,0,np.round(vals,1))
    x['value']=np.clip(vals,0,100)
    x=x.drop(columns=['factor','jitter'])
    if len(x)!=len(raw) or x[['topic_id','country_iso2','date']].duplicated().any():
        raise ValueError('Mutation synthétique invalide')
    return x


def dataset_row_metadata(features, labels, variant):
    d=features.merge(labels[['topic_id','label']],on='topic_id',validate='one_to_one')
    d['variant']=variant
    return d


def performance(block, decision):
    yy=block.label.eq('indetermine').to_numpy(bool)
    clear=~yy
    flags=decision
    return {
        'n':int(len(block)), 'n_indetermine':int(yy.sum()),'n_clear':int(clear.sum()),
        'recall_indetermine':round(float(flags[yy].mean()),5) if yy.any() else None,
        'false_review_clear':round(float(flags[clear].mean()),5) if clear.any() else None,
        'n_ambigues_non_detectes':int((~flags & yy).sum()),
        'n_clairs_revus':int((flags & clear).sum()),
    }


def develop(run_id):
    rid=v41.valid_id(run_id)
    dest=RUNS/rid
    if dest.exists():raise FileExistsError(f'Exécution déjà présente: {dest}')
    v41.legacy.manifest_hashes(v41.legacy.COPIED_ARCHIVE)
    v41.legacy.verify_topic_disjoint()
    # Verifie EXCLUSIVEMENT le developpement de la base synthetique.
    v41.ensure_synthetic_source('developpement')
    real_train,train_path=v41.legacy.read_split('train',with_labels=False)
    train_raw=v41.normalize_input(real_train)
    real_features,_=v41.extract_features(train_raw)
    if len(real_features)!=94:raise ValueError('TRAIN: 94 concepts attendus')
    classifier=v41.fit_k2(real_features)
    real_ind=v41.ambiguity_indicators(train_raw)

    pseries,plabels,psc=v41.synth_paths('developpement')
    dev_raw=v41.read_series(pseries,True)
    labels=pd.read_csv(plabels,encoding='utf-8-sig')[['topic_id','label']]
    if len(labels)!=400 or len(set(labels.topic_id))!=400:
        raise ValueError('400 labels DEV attendus')
    if set(dev_raw.topic_id)!=set(labels.topic_id):raise ValueError('Ids DEV incohérents')
    original=dataset_row_metadata(notes(dev_raw,classifier),labels,'original')
    if len(original)!=400:raise ValueError('400 concepts DEV initiaux attendus')
    aug_raw=make_attenuated(dev_raw,real_ind)
    augmented=dataset_row_metadata(notes(aug_raw,classifier),labels,'attenue_train_reel')
    if len(augmented)!=400:raise ValueError('Transformation DEV incomplète')
    # Indices presque intégralement effacés: ne pas traiter le label d'origine
    # comme une vérité après dégradation du signal.
    erased=(augmented.frac_zeros>=.95) | ((augmented.median_peak_index<10)&(augmented.median_dynamic_range<3))
    removed=augmented.loc[erased,['topic_id','label','frac_zeros','median_peak_index','median_dynamic_range']].copy()
    augmented=augmented.loc[~erased].copy()
    if len(augmented)<200:raise ValueError('Augmentation trop destructrice pour rester interprétable')
    all_dev=pd.concat([original,augmented],ignore_index=True)
    groups=all_dev.topic_id.to_numpy(str)
    y=all_dev.label.eq('indetermine').to_numpy(int)
    X=all_dev[v41.AMBIGUITY_FEATURES].to_numpy(float)
    if not np.isfinite(X).all():raise ValueError('Features ambiguïté non finies')
    if len(set(groups))!=400:raise ValueError('Perte de groupes originaux')
    splitter=StratifiedGroupKFold(n_splits=5,shuffle=True,random_state=42)
    oof=np.full(len(y),np.nan,dtype=float)
    splits=[]
    for i,(tr,va) in enumerate(splitter.split(X,y,groups)):
        if set(groups[tr]) & set(groups[va]):raise AssertionError('Fuite entre variantes')
        est=v41.make_detector()
        est.fit(X[tr],y[tr]);oof[va]=est.predict_proba(X[va])[:,1]
        splits.append({'fold':i,'topics_train':len(set(groups[tr])),'topics_test':len(set(groups[va])),
                       'n_indeterminate_test':int(y[va].sum())})
    if not np.isfinite(oof).all():raise ValueError('Scores OOF manquants')
    base_gate=all_dev.base_review.to_numpy(bool)
    selected,grid,selection_status=v41.choose_threshold(y.astype(bool),oof,base_gate)
    threshold=selected['threshold']
    decisions=(oof>=threshold)|base_gate
    per_variant={var:performance(g,decisions[g.index]) for var,g in all_dev.groupby('variant')}
    # Attention: le seuil est choisi sur ces OOF; ce n'est pas une évaluation indépendante.
    per_variant_targets={
        var:bool(v['recall_indetermine'] is not None and v['recall_indetermine']>=.80
                 and v['false_review_clear'] is not None and v['false_review_clear']<=.20)
        for var,v in per_variant.items()
    }
    detector=v41.make_detector().fit(X,y)
    real_train_predictions,_=v41.predict_all(classifier,detector,threshold,train_raw)
    # Les 23 TEST ne participent ni à la transformation ni au choix du seuil.
    real_test,_=v41.legacy.read_split('test',with_labels=False)
    real_test_predictions,_=v41.predict_all(classifier,detector,threshold,v41.normalize_input(real_test))
    if len(real_test_predictions)!=23:raise ValueError('23 TEST attendus')
    real_validation,_=v41.legacy.read_split('validation',with_labels=False)
    hist_preds,_=v41.predict_all(classifier,detector,threshold,v41.normalize_input(real_validation))
    hist_lab,_=v41.legacy.read_split('validation',with_labels=True)
    hist=hist_preds.merge(hist_lab[['topic_id','reference_label']].drop_duplicates(),on='topic_id',validate='one_to_one')
    historical_agreement=float((hist.classification==hist.reference_label).mean())
    # Matrice binaire sur le DEV ORIGINAL pour vérifier les sorties K2 inchangées.
    dc=original.loc[original.label.isin(('buzz','tendance'))]
    binary_cm=confusion_matrix(dc.label,dc.classification,labels=['buzz','tendance'])
    binary_f1=float(f1_score(dc.label,dc.classification,labels=['buzz','tendance'],average='macro'))
    binary_tendency_recall=float(binary_cm[1,1]/max(binary_cm[1].sum(),1))
    no_bad_quality_accepted=bool(all(
        not ((d.qa_signal.eq('ABSTENTION_QUALITE') & d.operational_gate.eq(CLEAR)).any())
        for d in (real_train_predictions,real_test_predictions)))
    goals={
        'f1_macro_synth_dev_ge_095':binary_f1>=.95,
        'rappel_tendance_synth_dev_ge_095':binary_tendency_recall>=.95,
        'indetermine_recall_OOF_both_variants_ge_080':all(v['recall_indetermine']>=.80 for v in per_variant.values()),
        'false_review_OOF_both_variants_le_020':all(v['false_review_clear']<=.20 for v in per_variant.values()),
        'never_accept_QA_abstention':no_bad_quality_accepted,
        'train_test_validation_disjoints':True,
    }

    dest.mkdir(parents=True,exist_ok=False)
    model_path=dest/'01_models'/'modele_v42.joblib'
    model_path.parent.mkdir(parents=True)
    artifact={
        'classifier':classifier,'ambiguity_detector':detector,
        'ambiguity_features':list(v41.AMBIGUITY_FEATURES),'ambiguity_threshold':threshold,
        'policy':'k2_real94_plus_domain_aligned_synthetic_dev_400_group_oof',
        'training_ids':sorted(set(real_train.topic_id)),'model_fit_cutoff':'2026-10',
        'train_sha256':sha(train_path),'dev_sha256':sha(pseries),
        'labels_dev_sha256':sha(plabels),'code_sha256':sha(Path(__file__)),
        'n_augmentation_variants_kept':int(len(augmented)),
    }
    joblib.dump(artifact,model_path)
    all_dev=all_dev[['topic_id','variant','label','classification','base_review']+v41.AMBIGUITY_FEATURES].copy()
    all_dev['ambiguity_oof_score']=oof
    all_dev['review_oof']=decisions
    emit_csv(dest/'02_dev_group_oof'/'details_oof_developpement.csv',all_dev)
    emit_csv(dest/'02_dev_group_oof'/'seuils_candidats.csv',pd.DataFrame(grid))
    emit_csv(dest/'02_dev_group_oof'/'variants_trop_degrades_exclus.csv',removed)
    # Est-ce que les caractéristiques atténuées se rapprochent des TRAIN réels ?
    shift_rows=[]
    focus=['median_dynamic_range','median_peak_index','median_active_fraction',
           'median_94m_mean','frac_zeros','spread_market_recent_ratio','median_year_over_year_change']
    for col in focus:
        val_train=real_ind[col].to_numpy(float)
        for tag,data in [('dev_original',original),('dev_attenue',augmented)]:
            v=data[col].to_numpy(float)
            qlo,qhi=np.percentile(v,[5,95])
            shift_rows.append({'feature':col,'reference':'train_reel_94','population':tag,
                'median_train_reel':round(float(np.median(val_train)),6),
                'median_population':round(float(np.median(v)),6),
                'fraction_train_outside_population_p05_p95':round(float(np.mean((val_train<qlo)|(val_train>qhi))),5)})
    emit_csv(dest/'02_dev_group_oof'/'audit_ecart_apres_attenuation.csv',pd.DataFrame(shift_rows))
    emit_csv(dest/'03_reel_train_94'/'predictions_train_qualite_interne.csv',real_train_predictions)
    emit_csv(dest/'04_reel_test_23'/'predictions_sans_labels.csv',real_test_predictions)
    emit_csv(dest/'05_historique_30'/'comparaison_reference_historique.csv',hist)
    summary={
        'status':'V42_DEVELOPMENT_COMPLETED_HOLDOUT_UNOPENED',
        'model_sha256':sha(model_path),'run':str(dest),
        'train_reel_94':94,'test_reel_23':23,'historical_reference_30':30,
        'train_test_validation_disjoints':True,'refit_binary_k2':True,
        'k':2,'dev_original_synth_400':400,
        'dev_augmented_kept':int(len(augmented)),
        'dev_augmented_removed_bad_evidence':int(len(removed)),
        'group_cv_splits':splits,
        'chosen_threshold':selected,'threshold_selection_status':selection_status,
        'oof_by_variant_not_independent_final_test':per_variant,
        'both_variants_meet_dev_goals':per_variant_targets,
        'binary_original_dev_f1':binary_f1,'binary_original_dev_cm':binary_cm.tolist(),
        'binary_original_dev_tendance_recall':binary_tendency_recall,
        'goals_dev':goals,'goals_dev_all_passed':bool(all(goals.values())),
        'historical_agreement_not_independent_accuracy':historical_agreement,
        'real_train_accepted_rate':float(real_train_predictions.operational_gate.eq(CLEAR).mean()),
        'real_test_accepted_rate_DIAGNOSTIC_ONLY':float(real_test_predictions.operational_gate.eq(CLEAR).mean()),
        'test_real_labels_accessed':False,'reserved_200_opened':False,
        'caveats':[
          'Les transformations conservent les labels de forme uniquement si les courbes restent observables',
          'Le choix du seuil sur la CV interne rend cette estimation optimiste',
          'Le test réel 23 est diagnostic, pas un jeu pour régler les seuils',
          'Aucun résultat ici ne certifie la précision sur de nouveaux concepts réels',
          'Ne pas ouvrir la réserve 200 avant un gel et une procédure de test finale séparée'
        ],'created_utc':datetime.now(timezone.utc).isoformat(),
    }
    emit_json(dest/'rapport_developpement_v42.json',summary)
    print(json.dumps({k:v for k,v in summary.items() if k not in ('group_cv_splits','caveats')},ensure_ascii=False,indent=2))


def predict(run_id,input_path,out):
    rid=v41.valid_id(run_id); source=RUNS/rid/'01_models'/'modele_v42.joblib'
    if not source.is_file():raise FileNotFoundError(source)
    if out.exists():raise FileExistsError(out)
    artifact=joblib.load(source)
    raw=v41.read_series(input_path,synthetic=False)
    features,audit=v41.extract_features(raw)
    eligible=set(features.topic_id) if not features.empty else set()
    if eligible:
        usable=raw.loc[raw.topic_id.isin(eligible)].copy()
        result,_=v41.predict_all(artifact['classifier'],artifact['ambiguity_detector'],artifact['ambiguity_threshold'],usable)
    else:
        result=pd.DataFrame(columns=['topic_id','classification','operational_gate','qa_signal'])
    missing=sorted(set(raw.topic_id)-eligible)
    if missing:
        extra=pd.DataFrame({'topic_id':missing,'classification':[None]*len(missing),
            'operational_gate':['ABSTENTION_QUALITE']*len(missing),
            'qa_signal':['HISTORIQUE_INSUFFISANT_OU_INCOMPLET']*len(missing),
            'score_orientation_non_calibre':[np.nan]*len(missing),
            'risque_ambiguite_synthetique_non_calibre':[np.nan]*len(missing)})
        result=pd.concat([result,extra],ignore_index=True,sort=False)
    if len(result)!=raw.topic_id.nunique():raise ValueError('Des concepts ont disparu')
    out.mkdir(parents=True,exist_ok=False)
    result['m2_v42_version']='K2+AMBIGUITE_SYNTH_DOMAINE_REEL_DEV'
    emit_csv(out/'predictions_v42.csv',result)
    emit_csv(out/'audit_features.csv',audit)
    emit_json(out/'provenance.json',{'model_sha256':sha(source),'input_sha256':sha(input_path),
                                     'score_non_calibre':True,'n_abstentions_historique':len(missing)})
    print(json.dumps({'status':'PREDICTED','n_topics':len(result),'out':str(out)},ensure_ascii=False))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest='command',required=True)
    q=sub.add_parser('develop');q.add_argument('--run-id',default='v42_domain_001')
    q=sub.add_parser('predict');q.add_argument('--run-id',default='v42_domain_001');q.add_argument('--input',required=True,type=Path);q.add_argument('--out',required=True,type=Path)
    args=ap.parse_args()
    if args.command=='develop': develop(args.run_id)
    else:predict(args.run_id,args.input,args.out)

if __name__=='__main__':main()
