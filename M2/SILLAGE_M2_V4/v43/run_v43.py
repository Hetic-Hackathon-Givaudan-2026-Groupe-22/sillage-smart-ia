#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SILLAGE M2 V4.3 — politique de fiabilite revisee, sans ecraser V4.2.

Commandes :
  py -3.12 SILLAGE_M2_V4/v43/run_v43.py develop --run-id v43_dev_001
  py -3.12 SILLAGE_M2_V4/v43/run_v43.py audit-real --run-id v43_dev_001
  py -3.12 SILLAGE_M2_V4/v43/run_v43.py predict --run-id v43_dev_001 --input chemin.csv --out mon_dossier

La classification K2 est refit sur TRAIN reel 94 SEULEMENT; le detecteur
apprend sur DEV synth clairs (original/attenue) + 32 paires ambiguës TRAIN.
Les 40 anciens cas 'indetermine' (saisonnier, divergence, signal faible)
ne sont PAS utilises comme verite terrain d'ambiguite. Ils sont archivé
comme diagnostics non etiquetes. Le reserve 200 n'est JAMAIS lu.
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

THIS = Path(__file__).resolve().parent
V4 = THIS.parent
sys.path.insert(0, str(V4/'v42'/'augmentation_indetermine'))
import run_augmentation as aug
v41 = aug.v41
v42 = aug.v42

RUNS = THIS/'runs'
CLEAR = 'CLASSIFICATION_EXPLOITABLE_SOUS_RESERVE_VALIDATION_METIER'
MODEL_VERSION = 'SILLAGE_M2_V43_K2_94M_FUTURE_UNCERTAINTY'


def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):
            h.update(chunk)
    return h.hexdigest()


def put_csv(path,df):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8-sig',newline='') as f:
        df.to_csv(f,index=False)


def put_json(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('x',encoding='utf-8') as f:
        json.dump(obj,f,ensure_ascii=False,indent=2,allow_nan=False)


def qa_v43(ind):
    """Qualite observable, regles conservatives PROVISOIRES a verifier metier.

    Une saison, un declin recent ou des pays differents ne sont pas un
    motif d'abstention. Un faible indice Google Trends n'est pas volume nul.
    """
    bad=(ind.n_countries.lt(2) |
        (ind.frac_zeros.ge(.97) & ind.median_peak_index.lt(8)) |
        (ind.median_dynamic_range.le(1) & ind.median_peak_index.lt(8)))
    doubt=(ind.n_countries.lt(3) |
        (ind.frac_zeros.ge(.90) & ind.median_peak_index.lt(15)) |
        (ind.median_dynamic_range.lt(4) & ind.median_peak_index.lt(15)))
    return pd.Series(np.select([bad,doubt],['ABSTENTION_QUALITE','REVUE_QUALITE'],
                     default='SIGNAL_ANALYSABLE'),index=ind.index)


def evidence_context(ind):
    """Annotations descriptives, JAMAIS des labels verites."""
    seasonal=(ind.median_lag12_detrended_corr.ge(.30) & ind.median_seasonal_eta.ge(.20))
    local=(ind.market_direction_mix.ge(1) | ind.spread_market_recent_ratio.ge(.90))
    return seasonal.to_numpy(bool),local.to_numpy(bool)


def measured_notes(raw,clf,labels=None,variant=None):
    feat,audit=v41.extract_features(raw)
    if feat.empty:raise ValueError('Aucune serie admissible')
    pred=clf.predict(feat)
    ind=v41.ambiguity_indicators(raw)
    result=pred.merge(ind,on='topic_id',validate='one_to_one',suffixes=('','_observed'))
    result['qa_candidate']=qa_v43(result).to_numpy()
    seasonal,local=evidence_context(result)
    result['context_saisonnier']=seasonal
    result['context_pays_divergents']=local
    if labels is not None:
        result=result.merge(labels[['topic_id','label']],on='topic_id',validate='one_to_one')
    if variant is not None:result['variant']=variant
    return result


def source_files(dataset_id):
    p=aug.DATA/v41.valid_id(dataset_id)
    manifest_path=p/'manifest_aug_train.json'
    if not manifest_path.is_file():raise FileNotFoundError(manifest_path)
    m=json.loads(manifest_path.read_text(encoding='utf-8'))
    names={'new_observations':'synthetic_ambiguities_train_only.csv',
           'labels':'labels_ambiguite_train_only.csv',
           'futures':'futurs_contrefactuels_AUDIT_SEULEMENT.csv',
           'combined':'VUE_TRAIN_REEL_94_PLUS_SYNTH_32.csv'}
    for key,name in names.items():
        if digest(p/name)!=m['hashes_new_files'][key]:
            raise ValueError(f'Empreinte invalide: {p/name}')
    return p,m


def prepare_dev(dataset_id):
    # Aucun appel de fonction a la reserve ici.
    v41.legacy.manifest_hashes(v41.legacy.COPIED_ARCHIVE)
    v41.legacy.verify_topic_disjoint()
    v41.ensure_synthetic_source('developpement')
    dataset,manifest=source_files(dataset_id)
    real,trainpath=v41.legacy.read_split('train',with_labels=False)
    if digest(trainpath)!=manifest['original_real_train_sha256']:
        raise ValueError('Le TRAIN reel a change depuis sa copie')
    if real.topic_id.nunique()!=94 or len(real)!=38070:
        raise ValueError('TRAIN reel non conforme')
    raw=v41.normalize_input(real)
    features,_=v41.extract_features(raw)
    if len(features)!=94:raise ValueError('Attendu 94 topics exploitables')
    classifier=v41.fit_k2(features)
    real_ind=v41.ambiguity_indicators(raw)
    pseries,plabels,_=v41.synth_paths('developpement')
    dev_raw=v41.read_series(pseries,True)
    labels=pd.read_csv(plabels,encoding='utf-8-sig')[['topic_id','label']]
    if len(labels)!=400 or len(set(labels.topic_id))!=400:raise ValueError('DEV 400 attendu')
    old_labels=measured_notes(dev_raw,classifier,labels,'original_dev')
    muted=v42.make_attenuated(dev_raw,real_ind)
    old_atten=measured_notes(muted,classifier,labels,'attenue_dev')
    erased=(old_atten.frac_zeros>=.95) | ((old_atten.median_peak_index<10)&(old_atten.median_dynamic_range<3))
    old_atten=old_atten.loc[~erased].copy()
    clear_orig=old_labels.loc[old_labels.label.isin(('buzz','tendance'))].copy()
    clear_atten=old_atten.loc[old_atten.label.isin(('buzz','tendance'))].copy()
    clear=pd.concat([clear_orig,clear_atten],ignore_index=True)
    new_raw=v41.read_series(dataset/'synthetic_ambiguities_train_only.csv',True)
    new_labels=pd.read_csv(dataset/'labels_ambiguite_train_only.csv',encoding='utf-8-sig')
    uncertain=measured_notes(new_raw,classifier,new_labels,'futurefork_train')
    if len(uncertain)!=32 or not uncertain.label.eq('indetermine').all():
        raise ValueError('32 futurs ambigus TRAIN attendus')
    if len(clear_orig)!=360:raise ValueError('360 scenarios clairs attendus')
    if set(clear.topic_id)&set(uncertain.topic_id):raise ValueError('Fuite entre familles')
    # Les 40 cas DEV anciennement indetermine ne sont pas utilisees comme labels.
    quarantined=old_labels.loc[old_labels.label.eq('indetermine')].copy()
    if len(quarantined)!=40:raise ValueError('40 anciens indetermines attendus')
    dev=pd.concat([clear,uncertain],ignore_index=True)
    return classifier,raw,real_ind,dev,quarantined,trainpath,pseries,plabels,dataset


def crossval_dev(dev):
    groups=dev.topic_id.to_numpy(str)
    y=dev.label.eq('indetermine').to_numpy(bool)
    x=dev[v41.AMBIGUITY_FEATURES].to_numpy(float)
    if not np.isfinite(x).all():raise ValueError('NaN/inf dans indicateurs')
    splitter=StratifiedGroupKFold(n_splits=5,random_state=42,shuffle=True)
    oof=np.full(len(dev),np.nan)
    fold_counts=[]
    for i,(tr,va) in enumerate(splitter.split(x,y,groups)):
        if set(groups[tr])&set(groups[va]):raise AssertionError('Fuite entre variantes')
        detector=v41.make_detector().fit(x[tr],y[tr].astype(int))
        oof[va]=detector.predict_proba(x[va])[:,1]
        fold_counts.append({'fold':i,'groups_val':int(len(set(groups[va]))),
                            'ambiguous_val':int(y[va].sum())})
    if not np.isfinite(oof).all():raise ValueError('OOF incomplet')
    # Selection du seuil sur validation INTERNE; jamais annoncer independante.
    # Le controle qualite est une revue distincte et ajoute au taux de revues.
    base_qa=dev.qa_candidate.ne('SIGNAL_ANALYSABLE').to_numpy(bool)
    selected,grid,status=v41.choose_threshold(y,oof,base_qa)
    threshold=float(selected['threshold'])
    decisions=(oof>=threshold) | base_qa
    tp=int((decisions&y).sum());fn=int((~decisions&y).sum())
    fp=int((decisions&~y).sum());tn=int((~decisions&~y).sum())
    out=dev[['topic_id','variant','label','classification','qa_candidate','context_saisonnier','context_pays_divergents']].copy()
    out['risk_oof_non_calibre']=oof
    out['review_oof']=decisions
    out['is_true_uncertain_synthetic']=y
    report={'threshold_selection_status':status,'threshold':threshold,
            'recall_uncertain_oof':tp/(tp+fn),
            'false_review_on_clear_oof':fp/(fp+tn),
            'tp':tp,'fn':fn,'fp':fp,'tn':tn,
            'detector_only_recall_uncertain_oof':float(np.mean(oof[y]>=threshold)),
            'detector_only_false_review_clear_oof':float(np.mean(oof[~y]>=threshold)),
            'n_groups':len(set(groups)), 'folds':fold_counts,
            'note':'Seuil optimise sur les memes OOF: diagnostic DEV, PAS evaluation independante.'}
    return threshold,report,out,pd.DataFrame(grid)


def predict_topics(clf,detector,threshold,raw):
    raw=v41.normalize_input(raw,reject_synthetic=False)
    all_topics=set(raw.topic_id)
    try:
        f,a=v41.extract_features(raw)
    except ValueError as exc:
        # On ne masque que le manque admissibilite; erreur de structure doit remonter.
        if 'Aucune' not in str(exc) and 'aucun' not in str(exc).lower():raise
        f=pd.DataFrame(columns=['topic_id']+v41.FEATURE_COLUMNS)
        a=pd.DataFrame()
    eligible=set(f.topic_id) if not f.empty else set()
    if eligible:
        us=raw.loc[raw.topic_id.isin(eligible)].copy()
        base=measured_notes(us,clf)
        risk=detector.predict_proba(base[v41.AMBIGUITY_FEATURES].to_numpy(float))[:,1]
        base['risque_ambiguite_synthetique_non_calibre']=np.round(risk,6)
        base['ambiguite_detectee']=risk>=threshold
        # Gating hiérarchique, sans confondre contexte et risque.
        base['operational_gate']=np.select([
            base.qa_candidate.eq('ABSTENTION_QUALITE'),
            base.qa_candidate.eq('REVUE_QUALITE'),
            base.ambiguite_detectee,
            (base.decision_status.eq('A_REVOIR') & base.distance_seuil_binaire.le(.025))
        ],['ABSTENTION_QUALITE','REVUE_QUALITE','REVUE_AMBIGUITE','REVUE_MODELE'],default=CLEAR)
        base['qa_signal']=base.qa_candidate
    else:
        base=pd.DataFrame(columns=['topic_id','classification','operational_gate','qa_signal'])
    absent=sorted(all_topics-eligible)
    if absent:
        extra=pd.DataFrame({'topic_id':absent,'classification':[None]*len(absent),
                'operational_gate':['ABSTENTION_QUALITE']*len(absent),
                'qa_signal':['HISTORIQUE_INSUFFISANT_OU_INCOMPLET']*len(absent),
                'risque_ambiguite_synthetique_non_calibre':[np.nan]*len(absent),
                'score_orientation_non_calibre':[np.nan]*len(absent),
                'context_saisonnier':[False]*len(absent),
                'context_pays_divergents':[False]*len(absent)})
        base=pd.concat([base,extra],ignore_index=True,sort=False)
    if base.topic_id.nunique()!=len(all_topics):raise RuntimeError('Concept perdu')
    dates=raw.groupby('topic_id').date.max().dt.strftime('%Y-%m').to_dict()
    base['as_of_month']=base.topic_id.map(dates)
    base['m2_version']=MODEL_VERSION
    base['score_est_probabilite']=False
    base['risque_ambiguite_est_probabilite_reelle']=False
    base['scope_classification']='GLOBAL_CONCEPT_MULTI_PAYS'
    base=base.sort_values('topic_id').reset_index(drop=True)
    return base,a


def develop(run_id,dataset_id):
    run_id=v41.valid_id(run_id)
    dest=RUNS/run_id
    if dest.exists():raise FileExistsError(f'Le run existe deja: {dest}')
    clf,real_raw,real_ind,dev,quarantined,trainpath,pseries,plabels,dataset=prepare_dev(dataset_id)
    threshold,dev_summary,oof,grid=crossval_dev(dev)
    detector=v41.make_detector().fit(dev[v41.AMBIGUITY_FEATURES].to_numpy(float),
                                      dev.label.eq('indetermine').to_numpy(int))
    pred_train,_=predict_topics(clf,detector,threshold,real_raw)
    dev_orig=dev.loc[dev.variant.eq('original_dev')]
    clear_orig=dev_orig.loc[dev_orig.label.isin(('buzz','tendance'))]
    cm=confusion_matrix(clear_orig.label,clear_orig.classification,labels=['buzz','tendance'])
    f1=float(f1_score(clear_orig.label,clear_orig.classification,labels=['buzz','tendance'],average='macro'))
    tendencies=float(cm[1,1]/max(cm[1].sum(),1))
    qa_safe=not bool((pred_train.operational_gate.eq(CLEAR)&pred_train.qa_signal.eq('ABSTENTION_QUALITE')).any())
    allclear=dev_summary['false_review_on_clear_oof']
    goals={
      'dev_f1_synth_clear_ge_095':f1>=.95,
      'dev_tendance_recall_ge_095':tendencies>=.95,
      'dev_true_future_uncertainty_recall_oof_ge_080':dev_summary['recall_uncertain_oof']>=.80,
      'dev_false_reviews_clear_oof_le_020':allclear<=.20,
      'no_accepted_quality_abstention_train':qa_safe,
      'disjoint_real_splits':True,
    }
    dest.mkdir(parents=True,exist_ok=False)
    model_file=dest/'01_models'/'modele_v43.joblib'
    model_file.parent.mkdir(parents=True)
    artifact={
      'classifier':clf,'ambiguity_detector':detector,'ambiguity_threshold':threshold,
      'ambiguity_features':list(v41.AMBIGUITY_FEATURES),
      'model_version':MODEL_VERSION,'train_cutoff':'2026-10',
      'train_real_sha256':digest(trainpath),
      'dev_synth_sha256':digest(pseries),'dev_label_sha256':digest(plabels),
      'futurefork_train_sha256':digest(dataset/'synthetic_ambiguities_train_only.csv'),
      'code_sha256':digest(Path(__file__)),
      'trained_k2_on_real_only':True,
      'training_labels_for_detector':'360 DEV clear topics + attenuation + 32 TRAIN futurefork topics',
      'old_ambiguous_labels_used_for_training':False,
      'score_is_calibrated_probability':False,
      'threshold_selected_on_dev_oof_not_independent':True,
    }
    joblib.dump(artifact,model_file)
    put_csv(dest/'02_dev_group_oof'/'details_OOF.csv',oof)
    put_csv(dest/'02_dev_group_oof'/'seuils_OOF.csv',grid)
    put_csv(dest/'02_dev_group_oof'/'anciens_indetermines_quarantaine_DESCRIPTIF.csv',quarantined)
    put_csv(dest/'03_train_reel_94'/'gates_train_interne.csv',pred_train)
    summary={'status':'V43_DEV_COMPLETE_RESERVE_NON_LUE',
      'run':str(dest),'model_sha256':digest(model_file),
      'train_reel_94':94, 'k':2, 'n_clear_orig':int(len(clear_orig)),
      'n_true_uncertain_train':32,'n_old_indeterminate_quarantined':len(quarantined),
      'dev_oof':dev_summary,'dev_classification_f1':f1,
      'dev_tendance_recall':tendencies,'dev_cm':cm.tolist(),
      'train_real_gate_counts':{str(k):int(v) for k,v in pred_train.operational_gate.value_counts().items()},
      'train_real_accepted_rate_DIAGNOSTIC':round(float(pred_train.operational_gate.eq(CLEAR).mean()),5),
      'goals':goals,'goals_dev_passed':bool(all(goals.values())),
      'real_test_23_opened':False,'historical_label_30_opened':False,
      'reserve_200_opened':False,
      'warning':('Les labels des 32 futurs jumeaux sont synthetiques et ne constituent pas une verite '
                 'metier; 5fold OOF sert aussi au choix du seuil. La CV est NON independante; '
                 'les cas saisonniers/pays divergents ne sont pas labels ambigus par principe.'),
      'created_utc':datetime.now(timezone.utc).isoformat()}
    put_json(dest/'rapport_developpement_v43.json',summary)
    print(json.dumps({k:summary[k] for k in ('status','model_sha256','train_reel_94','k','dev_oof','dev_classification_f1','dev_tendance_recall','dev_cm','train_real_gate_counts','train_real_accepted_rate_DIAGNOSTIC','goals','goals_dev_passed','real_test_23_opened','reserve_200_opened')},indent=2,ensure_ascii=False))


def load_model(run_id):
    run_id=v41.valid_id(run_id)
    path=RUNS/run_id/'01_models'/'modele_v43.joblib'
    if not path.is_file():raise FileNotFoundError(path)
    a=joblib.load(path) # TRUSTED local artefact only
    if a.get('model_version')!=MODEL_VERSION:raise ValueError('Mauvais modele')
    if a.get('ambiguity_features')!=v41.AMBIGUITY_FEATURES:raise ValueError('Schema incompatible')
    return a,path


def audit_real(run_id):
    a,model_file=load_model(run_id)
    dest=RUNS/v41.valid_id(run_id)/'04_audit_reel_23_et_historique_30'
    if dest.exists():raise FileExistsError(dest)
    real_test,_=v41.legacy.read_split('test',with_labels=False)
    pred_test,_=predict_topics(a['classifier'],a['ambiguity_detector'],a['ambiguity_threshold'],real_test)
    if len(pred_test)!=23:raise ValueError('23 TEST attendus')
    real_val,_=v41.legacy.read_split('validation',with_labels=False)
    pred_hist,_=predict_topics(a['classifier'],a['ambiguity_detector'],a['ambiguity_threshold'],real_val)
    lab,_=v41.legacy.read_split('validation',with_labels=True)
    hist=pred_hist.merge(lab[['topic_id','reference_label']].drop_duplicates(),on='topic_id',validate='one_to_one')
    agree=float(hist.classification.eq(hist.reference_label).mean())
    dest.mkdir(parents=True,exist_ok=False)
    put_csv(dest/'test_23_sans_labels_DIAGNOSTIC.csv',pred_test)
    put_csv(dest/'historique_30_accord_non_independant.csv',hist)
    report={'status':'AUDIT_REEL_SANS_FIT', 'source_model_sha256':digest(model_file),
        'test_topics':len(pred_test),
        'gates_test':{str(k):int(v) for k,v in pred_test.operational_gate.value_counts().items()},
        'historical_agreement_not_independent_accuracy':agree,
        'test_real_accuracy':None,
        'warning':'TEST reel 23 deja analyse pendant le developpement historique; aucune accuracy sans nouveaux labels.'}
    put_json(dest/'rapport_reel.json',report)
    print(json.dumps(report,indent=2,ensure_ascii=False))


def infer(run_id,input_path,out):
    a,model_file=load_model(run_id)
    if out.exists():raise FileExistsError(out)
    input_path=Path(input_path)
    if not input_path.is_file():raise FileNotFoundError(input_path)
    raw=v41.read_series(input_path,synthetic=False)
    result,audit=predict_topics(a['classifier'],a['ambiguity_detector'],a['ambiguity_threshold'],raw)
    out.mkdir(parents=True,exist_ok=False)
    put_csv(out/'predictions_v43.csv',result)
    if not audit.empty:put_csv(out/'audit_features.csv',audit)
    put_json(out/'provenance.json',{'model_version':MODEL_VERSION,
       'model_sha256':digest(model_file),'input_sha256':digest(input_path),
       'scores_non_calibres':True,'aucun_futur_utilise':True,
       'global_concept_not_country_specific':True})
    print(json.dumps({'status':'PREDICTED','n_topics':len(result),'out':str(out)},ensure_ascii=False))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    q=sub.add_parser('develop');q.add_argument('--run-id',default='v43_dev_001');q.add_argument('--dataset-id',default='train_ambig_futur_v1')
    q=sub.add_parser('audit-real');q.add_argument('--run-id',default='v43_dev_001')
    q=sub.add_parser('predict');q.add_argument('--run-id',default='v43_dev_001');q.add_argument('--input',required=True,type=Path);q.add_argument('--out',required=True,type=Path)
    args=parser.parse_args()
    if args.command=='develop':develop(args.run_id,args.dataset_id)
    elif args.command=='audit-real':audit_real(args.run_id)
    else:infer(args.run_id,args.input,args.out)

if __name__=='__main__':main()
