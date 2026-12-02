#!/usr/bin/env python3
"""SILLAGE M2 V4.1: apprentissage K2 réel + revue d'ambiguité synthétique.

Usage (à la racine Givaudan):
py -3.12 SILLAGE_M2_V4/v41/run_v41.py develop --run-id v41_dev_001
py -3.12 SILLAGE_M2_V4/v41/run_v41.py freeze --run-id v41_dev_001
py -3.12 SILLAGE_M2_V4/v41/run_v41.py final --run-id v41_dev_001 --confirm-open-reserve
py -3.12 SILLAGE_M2_V4/v41/run_v41.py predict --run-id v41_dev_001 --input mon.csv --out mon_dossier

JAMAIS de suppression, aucun refit sur les réserves, aucune modification de M2 V4 original.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys
import re

import joblib
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.metrics import (accuracy_score, balanced_accuracy_score, confusion_matrix,
                             f1_score, precision_recall_fscore_support, recall_score)
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.preprocessing import StandardScaler

V4=Path(__file__).resolve().parents[1]
PROJECT=V4/'v41'
RUNS=PROJECT/'runs'
SYN=V4/'validation_synthetique'/'jeu_synthetique_600_v1'
sys.path.insert(0,str(V4))
import run_m2_v4 as legacy
from src.m2_model import M2V4, FEATURE_COLUMNS, individual_score, normalize_input, extract_features

AMBIGUITY_FEATURES=[
 'n_countries','frac_zeros','frac_recent_zeros','median_12m_mean','median_94m_mean',
 'median_dynamic_range','median_peak_index','median_active_fraction',
 'median_lag12_detrended_corr','median_seasonal_eta','median_abs_recent_change',
 'fraction_markets_rising','fraction_markets_falling','market_direction_mix',
 'spread_market_recent_ratio','median_recent_to_peak',
 'median_recent_variability','median_year_over_year_change',
]
CLASS_ORDER=['buzz','tendance']


def shasum(p:Path)->str:
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1<<20),b''):h.update(b)
 return h.hexdigest()

def json_out(path:Path,obj):
 with path.open('x',encoding='utf-8') as f:
  json.dump(obj,f,ensure_ascii=False,indent=2,allow_nan=False)

def csv_out(path:Path,frame:pd.DataFrame):
 with path.open('x',encoding='utf-8-sig',newline='') as f:frame.to_csv(f,index=False)

def valid_id(s:str)->str:
 if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}',s):raise ValueError('run-id invalide')
 return s

def ensure_synthetic_source(scope="developpement"):
 """DEV vérifie seulement les fichiers DEV. Les réserves ne sont lues qu’en final."""
 if scope not in ("developpement","all"):raise ValueError(scope)
 manifest_path=SYN/'manifest_sha256.json'
 if not manifest_path.is_file():raise FileNotFoundError(manifest_path)
 manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
 for relative,item in manifest['files'].items():
  if scope=='developpement' and 'developpement_400/' not in relative.replace('\\','/'):continue
  p=SYN/relative
  if not p.is_file() or shasum(p)!=item['sha256']:
   raise RuntimeError(f'Intégrité de la base synthétique invalidée : {p}')
 return manifest

def synth_paths(split):
 # AUCUN accès à reserve_200 par develop() ou freeze().
 if split=='developpement':
  p=SYN/'data'/'developpement_400'
  return (p/'series_m2_developpement_400.csv',p/'labels_developpement_400.csv',p/'scenarios_developpement_400.csv')
 if split=='reserve':
  p=SYN/'data'/'reserve_200'
  return (p/'series_m2_reserve_200.csv',p/'NE_PAS_OUVRIR_AVANT_GEL_labels_reserve_200.csv',p/'NE_PAS_OUVRIR_AVANT_GEL_scenarios_reserve_200.csv')
 raise ValueError(split)


def read_series(path,synthetic):
 raw=pd.read_csv(path,encoding='utf-8-sig',low_memory=False)
 if synthetic:
  if 'is_synthetic' not in raw or not raw.is_synthetic.astype(str).str.strip().str.lower().eq('true').all():
   raise ValueError('Les entrées synthétiques doivent avoir is_synthetic=True')
 return normalize_input(raw,reject_synthetic=not synthetic)


def _seasonal_metrics(x:np.ndarray):
 # Detrend with centered 12m moving average: avoids treating monotonic trends as seasonality.
 if len(x)<36 or np.std(x)<1e-8:return 0.,0.
 trend=pd.Series(x).rolling(12,min_periods=1,center=True).mean().to_numpy()
 resid=x-trend
 a,b=resid[:-12],resid[12:]
 if np.std(a)<1e-6 or np.std(b)<1e-6:corr=0.
 else:corr=float(np.corrcoef(a,b)[0,1])
 # Month-of-year explanatory power of detrended residuals.
 mu=float(np.mean(resid)); ss=float(np.sum((resid-mu)**2))
 if ss<1e-6:eta=0.
 else:
  labels=np.arange(len(x))%12
  ss_between=sum(int(np.sum(labels==j))*(float(np.mean(resid[labels==j]))-mu)**2 for j in range(12))
  eta=float(np.clip(ss_between/ss,0,1))
 return float(np.clip(corr,-1,1)),eta


def ambiguity_indicators(raw:pd.DataFrame)->pd.DataFrame:
 """Indicateurs AVEUGLES au label, au scénario et au score M2.

 Ne jamais fournir un target 'label' ou des métadonnées du générateur.
 """
 rows=[]
 for topic,dt in raw.groupby('topic_id',sort=True):
  markets=[]
  for country,g in dt.groupby('country_iso2',sort=True):
   x=g.sort_values('date').value.to_numpy(float)
   if len(x)<24:continue
   old=float(np.mean(x[-24:-12])); recent=float(np.mean(x[-12:])); allmean=float(np.mean(x))
   seasonal_corr,eta=_seasonal_metrics(x)
   recent_diff=(recent-old)/max(old,5.)
   markets.append({
    'zero':float(np.mean(x==0)),'zero12':float(np.mean(x[-12:]==0)),
    'recent':recent,'mean':allmean,'peak':float(np.max(x)),
    'dynamic_range':float(np.percentile(x,90)-np.percentile(x,10)),
    'active':float(np.mean(x>=10)),
    'season_corr':seasonal_corr,'season_eta':eta,
    'slope':recent-old,'relative_change':recent_diff,
    'recent_to_peak':recent/max(float(np.max(x)),1.),
    'recent_variability':float(np.std(x[-12:])/max(recent,5.))
   })
  if not markets:continue
  cols=pd.DataFrame(markets)
  rising=cols.slope.gt(3)
  falling=cols.slope.lt(-3)
  mixed=int(rising.any() and falling.any())
  ratios=(cols.recent/cols['mean'].clip(lower=5)).to_numpy(float)
  rows.append({
   'topic_id':str(topic),'n_countries':int(len(markets)),
   'frac_zeros':float(cols.zero.mean()),
   'frac_recent_zeros':float(cols.zero12.mean()),
   'median_12m_mean':float(cols.recent.median()),
   'median_94m_mean':float(cols['mean'].median()),
   'median_dynamic_range':float(cols.dynamic_range.median()),
   'median_peak_index':float(cols.peak.median()),
   'median_active_fraction':float(cols.active.median()),
   'median_lag12_detrended_corr':float(cols.season_corr.median()),
   'median_seasonal_eta':float(cols.season_eta.median()),
   'median_abs_recent_change':float(cols.slope.abs().median()),
   'fraction_markets_rising':float(rising.mean()),
   'fraction_markets_falling':float(falling.mean()),
   'market_direction_mix':float(mixed),
   'spread_market_recent_ratio':float(np.percentile(ratios,90)-np.percentile(ratios,10)),
   'median_recent_to_peak':float(cols.recent_to_peak.median()),
   'median_recent_variability':float(cols.recent_variability.median()),
   'median_year_over_year_change':float(cols.relative_change.median()),
  })
 frame=pd.DataFrame(rows)
 if frame.empty or not np.isfinite(frame[AMBIGUITY_FEATURES].to_numpy(dtype=float)).all():
  raise ValueError('Indicateurs ambiguité manquants ou non finis')
 return frame


def fit_k2(train_features):
 x=train_features[FEATURE_COLUMNS].to_numpy(float)
 scaler=StandardScaler().fit(x)
 km=KMeans(n_clusters=2,n_init=20,random_state=42).fit(scaler.transform(x))
 personal=individual_score(train_features)
 means={int(k):float(personal[km.labels_==k].mean()) for k in range(2)}
 return M2V4(scaler=scaler,kmeans=km,cluster_means=means,
             k_diagnostic={'chosen_k':2,'experimental_fixed_k':True,
                           'cluster_sizes':np.bincount(km.labels_,minlength=2).tolist()})


def make_detector():
 return ExtraTreesClassifier(n_estimators=240,max_depth=8,min_samples_leaf=3,
                             class_weight='balanced',random_state=42,n_jobs=-1)


def choose_threshold(y,proba,base_gate):
 """Seuil sur OOF DEV, évalué avec la politique de revue complète.

 OOF est de la validation interne pour ajuster le seuil, pas validation finale.
 """
 goals=[]
 for t in np.arange(.10,.951,.025):
  decision=(proba>=t) | base_gate
  tp=int((decision & y).sum()); fn=int((~decision & y).sum())
  fp=int((decision & ~y).sum()); tn=int((~decision & ~y).sum())
  recall=tp/max(tp+fn,1); fpr=fp/max(fp+tn,1)
  goals.append({'threshold':round(float(t),4),'recall_ambigue':float(recall),
                'false_review_rate_clear':float(fpr),'tp':tp,'fn':fn,'fp':fp,'tn':tn})
 feasible=[r for r in goals if r['recall_ambigue']>=.80 and r['false_review_rate_clear']<=.20]
 if feasible:
  selected=sorted(feasible,key=lambda r:(r['false_review_rate_clear'],-r['recall_ambigue'],r['threshold']))[0]
  status='CRITERES_DEV_ATTEINTS'
 else:
  # Ne jamais annoncer une validation réussie si aucun seuil n'atteint les cibles.
  selected=sorted(goals,key=lambda r:(3*max(0,.80-r['recall_ambigue']) +
                                      2*max(0,r['false_review_rate_clear']-.20),
                                      -r['recall_ambigue'],r['false_review_rate_clear']))[0]
  status='OBJECTIFS_DEV_NON_ATTEINTS'
 return selected,goals,status


def qa_rules(ind):
 """Règles prudentes de qualité observée, non calibrées sur métier.

 Faible intérêt récent != donnée manquante; ne pas bloquer un buzz terminé pour ce seul motif.
 """
 low=((ind.frac_zeros>=.95)&(ind.median_peak_index<15)) | ((ind.median_dynamic_range<4)&(ind.median_peak_index<15))
 partial=ind.n_countries.lt(2)
 suspect=(ind.frac_zeros.ge(.75)&(ind.median_dynamic_range<15)) | ind.n_countries.lt(3)
 return np.select([low,partial,suspect],['ABSTENTION_QUALITE','REVUE_QUALITE','REVUE_QUALITE'],default='SIGNAL_ANALYSABLE')


def predict_all(model,detector,threshold,raw):
 f,a=extract_features(raw)
 if f.empty:raise ValueError('Aucune série complète admissible')
 base=model.predict(f)
 ind=ambiguity_indicators(raw)
 if set(ind.topic_id)!=set(base.topic_id):raise ValueError('Qualité: couverture topics incohérente')
 out=base.merge(ind,on='topic_id',validate='one_to_one',suffixes=('','_qa'))
 risk=detector.predict_proba(out[AMBIGUITY_FEATURES].to_numpy(float))[:,1]
 out['risque_ambiguite_synthetique_non_calibre']=np.round(risk,6)
 out['qa_signal']=qa_rules(out)
 out['ambiguite_detectee']=risk>=threshold
 out['operational_gate']=np.select([
  out.qa_signal.eq('ABSTENTION_QUALITE'),
  out.ambiguite_detectee,
  out.qa_signal.eq('REVUE_QUALITE'),
  (out.decision_status.eq('A_REVOIR') & (out.distance_seuil_binaire<=.025))
 ],['ABSTENTION_QUALITE','REVUE_AMBIGUITE','REVUE_QUALITE','REVUE_MODELE'],
 default='CLASSIFICATION_EXPLOITABLE_SOUS_RESERVE_VALIDATION_METIER')
 out['m2_v41_version']='K2_94M_PLUS_DETECTEUR_SYNTH_400'
 out['score_est_probabilite']=False
 out['risque_ambiguite_est_probabilite_reelle']=False
 return out,a


def scores(join,reference_col='label'):
 clear=join[join[reference_col].isin(CLASS_ORDER)]
 amb=join[join[reference_col]=='indetermine']
 if clear.empty:raise ValueError('Aucun label exploitable')
 cm=confusion_matrix(clear[reference_col],clear.classification,labels=CLASS_ORDER)
 flagged=join.operational_gate.ne('CLASSIFICATION_EXPLOITABLE_SOUS_RESERVE_VALIDATION_METIER')
 return {
  'n_all':int(len(join)),'n_clear':int(len(clear)),'n_indeterminate':int(len(amb)),
  'binary_accuracy_on_clear_including_reviewed':float(accuracy_score(clear[reference_col],clear.classification)),
  'binary_f1_macro_on_clear':float(f1_score(clear[reference_col],clear.classification,labels=CLASS_ORDER,average='macro',zero_division=0)),
  'confusion_rows_true_buzz_tendance_cols_pred_buzz_tendance':cm.tolist(),
  'FN_tendance':int(cm[1,0]),'FP_tendance':int(cm[0,1]),
  'indeterminate_detected_by_gate':int(flagged.loc[amb.index].sum()),
  'indeterminate_recall_gate':float(flagged.loc[amb.index].mean()) if len(amb) else None,
  'clear_reviewed_by_gate':int(flagged.loc[clear.index].sum()),
  'false_review_rate_clear':float(flagged.loc[clear.index].mean()) if len(clear) else None,
  'coverage_clear':float((~flagged.loc[clear.index]).mean()) if len(clear) else None,
  'errors_on_accepted':int((clear.loc[~flagged.loc[clear.index],'classification']!=clear.loc[~flagged.loc[clear.index],reference_col]).sum()),
  'accepted_clear_n':int((~flagged.loc[clear.index]).sum()),
 }


def load_artifact(run_id):
 model_file=RUNS/valid_id(run_id)/'01_models'/'modele_v41.joblib'
 if not model_file.is_file():raise FileNotFoundError(model_file)
 artifact=joblib.load(model_file)
 if not getattr(artifact.get('classifier'),'is_fitted',False):raise ValueError('K2 non entraîne')
 if list(artifact['ambiguity_features'])!=AMBIGUITY_FEATURES:raise ValueError('Contrat features modifié')
 return artifact,model_file


def develop(args):
 rid=valid_id(args.run_id);run=RUNS/rid
 if run.exists():raise FileExistsError(f'Run déjà existant, refus écrasement: {run}')
 if not legacy.COPIED_ARCHIVE.is_dir():raise FileNotFoundError('Exécuter V4 init avant V4.1')
 legacy.manifest_hashes(legacy.COPIED_ARCHIVE)
 legacy.verify_topic_disjoint()
 ensure_synthetic_source()
 train,_=legacy.read_split('train',with_labels=False)
 test,_=legacy.read_split('test',with_labels=False)
 validation,_=legacy.read_split('validation',with_labels=False)
 train_ids=set(train.topic_id);test_ids=set(test.topic_id);val_ids=set(validation.topic_id)
 if len(train_ids)!=94 or len(test_ids)!=23 or len(val_ids)!=30 or train_ids&test_ids or train_ids&val_ids or test_ids&val_ids:raise ValueError('SPLITS non disjoints')
 cutoff=pd.to_datetime(train.period_start).max()
 tr,qa_train=legacy.features_from_frame(train,cutoff,expected=94)
 model=fit_k2(tr)
 devseries,devlabels,devscenarios=synth_paths('developpement')
 raw=read_series(devseries,True)
 feat,faudit=extract_features(raw)
 if len(feat)!=400:raise ValueError('Attendu 400 concepts synthétiques')
 predictions=model.predict(feat)
 indicators=ambiguity_indicators(raw)
 trainmatrix=indicators[AMBIGUITY_FEATURES].to_numpy(float)
 labels=pd.read_csv(devlabels,encoding='utf-8-sig')
 if len(labels)!=400 or set(labels.topic_id)!=set(feat.topic_id):raise ValueError('Labels dev mal alignés')
 training=indicators[['topic_id']].merge(labels[['topic_id','label']],on='topic_id',validate='one_to_one')
 y=training.label.eq('indetermine').to_numpy(bool)
 if np.sum(y)!=40:raise ValueError('Attendu 40 cas indéterminés dans DEV')
 detector=make_detector()
 cv=StratifiedKFold(n_splits=5,shuffle=True,random_state=42)
 oof=cross_val_predict(detector,trainmatrix,y.astype(int),cv=cv,method='predict_proba',n_jobs=1)[:,1]
 # Politique opérationnelle entière en validation croisée : QA + ancienne incertitude + détecteur.
 diagnostic_base=model.predict(feat).merge(indicators,on='topic_id',validate='one_to_one',suffixes=('','_qa'))
 base_gate_by_topic=(qa_rules(diagnostic_base)!='SIGNAL_ANALYSABLE') | (
  diagnostic_base.decision_status.eq('A_REVOIR') & (diagnostic_base.distance_seuil_binaire<=.025))
 base_gate_by_topic=pd.Series(base_gate_by_topic.to_numpy(bool),index=diagnostic_base.topic_id)
 base_gate=base_gate_by_topic.reindex(indicators.topic_id).to_numpy(bool)
 selected,threshold_grid,selection_status=choose_threshold(y,oof,base_gate)
 detector.fit(trainmatrix,y.astype(int))
 dev_pred,_=predict_all(model,detector,selected['threshold'],raw)
 dev_pred=dev_pred.merge(labels[['topic_id','label']],on='topic_id',validate='one_to_one')
 dev_pred=dev_pred.merge(pd.read_csv(devscenarios,usecols=['topic_id','scenario_family']),on='topic_id',validate='one_to_one')
 dev_pred['oof_ambiguite_synthetique']=pd.Series(oof,index=indicators.topic_id).reindex(dev_pred.topic_id).to_numpy()
 # OOF: gate de diagnostic cross-validation; on ne le confond PAS avec full-fit.
 cv_flags=(dev_pred['oof_ambiguite_synthetique'].to_numpy()>=selected['threshold'])
 dev_pred['oof_ambiguite_detectee']=cv_flags
 combined_oof=cv_flags | base_gate_by_topic.reindex(dev_pred.topic_id).to_numpy(bool)
 selected_oof={'indetermine_recall':float(np.mean(combined_oof[dev_pred.label.eq('indetermine')])),
               'false_review_clear':float(np.mean(combined_oof[dev_pred.label.ne('indetermine')])),
               'detector_only_recall_indetermine':float(np.mean(cv_flags[dev_pred.label.eq('indetermine')])),
               'detector_only_false_review_clear':float(np.mean(cv_flags[dev_pred.label.ne('indetermine')]))}
 dev_metrics=scores(dev_pred)
 dev_baseline_flags=dev_pred.decision_status.eq('A_REVOIR')
 dev_reference_flags=dev_pred.label.eq('indetermine')
 legacy_ambiguity_stats={
  'n_indeterminate_flagged_baseline':int((dev_baseline_flags & dev_reference_flags).sum()),
  'n_indeterminate':int(dev_reference_flags.sum()),
  'clear_flagged_baseline':int((dev_baseline_flags & ~dev_reference_flags).sum()),
  'n_clear':int((~dev_reference_flags).sum()),
 }
 dev_family=[]
 for family,g in dev_pred.groupby('scenario_family',sort=True):
  tagged=g.label.eq('indetermine')
  dev_family.append({'scenario_family':family,'label':g.label.iloc[0],
    'n':int(len(g)),'n_predictions_tendance':int(g.classification.eq('tendance').sum()),
    'n_binary_correct_if_clear':int(g.classification.eq(g.label).sum()) if not tagged.any() else None,
    'n_revue_baseline':int(g.decision_status.eq('A_REVOIR').sum()),
    'n_revue_v41':int(g.operational_gate.ne('CLASSIFICATION_EXPLOITABLE_SOUS_RESERVE_VALIDATION_METIER').sum()),
    'n_abstention_qualite':int(g.operational_gate.eq('ABSTENTION_QUALITE').sum())})
 # Test et validation réels : modèle figé; les labels historiques ne participent pas aux réglages.
 real_preds={}
 for key,frame in [('test',test),('validation',validation)]:
  clean=normalize_input(frame)
  pred,_=predict_all(model,detector,selected['threshold'],clean)
  expected=23 if key=='test' else 30
  if len(pred)!=expected:raise ValueError(f'{key}: {len(pred)} != {expected}')
  real_preds[key]=pred
 # Seul endroit où les étiquettes réelles historiques sont consultées.
 historical,_=legacy.read_split('validation',with_labels=True)
 historical_labels=historical[['topic_id','reference_label']].drop_duplicates()
 histor=real_preds['validation'].merge(historical_labels,on='topic_id',validate='one_to_one')
 hmet,hcm,hby=legacy.metrics_of_labeled(histor)
 # Invariants d'identité synthétique et réel.
 assert all(not x.startswith('syn_') for x in train_ids)
 assert len(train_ids|test_ids|val_ids)==147
 run.mkdir(parents=True,exist_ok=False)
 for folder in ('01_models','02_developpement_synth_400','03_test_reel_23','04_validation_historique_30','05_interface_m3'):(run/folder).mkdir()
 bundle={
  'classifier':model,'ambiguity_detector':detector,'ambiguity_features':AMBIGUITY_FEATURES,
  'ambiguity_threshold':selected['threshold'],
  'policy':'k2_94m_classifier_real_train_plus_synthetic_ambiguity_detector_dev400',
  'train_topics_sha256':shasum(legacy.COPIED_ARCHIVE/legacy.SPLITS['train']),
  'dev_labels_sha256':shasum(devlabels),'dev_series_sha256':shasum(devseries),
  'model_fit_cutoff':cutoff.strftime('%Y-%m'),
  'training_ids':sorted(train_ids),
 }
 model_path=run/'01_models'/'modele_v41.joblib'
 joblib.dump(bundle,model_path)
 csv_out(run/'01_models'/'features_train_94.csv',tr)
 csv_out(run/'02_developpement_synth_400'/'predictions_developpement.csv',dev_pred)
 csv_out(run/'02_developpement_synth_400'/'choix_seuil_oof.csv',pd.DataFrame(threshold_grid))
 csv_out(run/'02_developpement_synth_400'/'comparaison_par_scenario.csv',pd.DataFrame(dev_family))
 csv_out(run/'02_developpement_synth_400'/'erreurs_binaires_dev.csv',dev_pred.loc[dev_pred.label.isin(CLASS_ORDER) & (dev_pred.classification!=dev_pred.label)])
 clear_dev=dev_pred.loc[dev_pred.label.isin(CLASS_ORDER)]
 mat_dev=confusion_matrix(clear_dev.label,clear_dev.classification,labels=CLASS_ORDER)
 csv_out(run/'02_developpement_synth_400'/'matrice_confusion_dev.csv',pd.DataFrame(mat_dev,index=['vrai_buzz','vrai_tendance'],columns=['predit_buzz','predit_tendance']))
 json_out(run/'02_developpement_synth_400'/'rapport_dev.json',{
  'data_type':'SYNTHETIQUE_DEV_400', 'not_an_independent_validation':True,
  'base_fit_real_train_only':True,'ambiguity_detector_fit_on_synthetic_development':True,
  'ambiguity_oof_5fold':selected_oof,'threshold_selected':selected,
  'threshold_selection_status':selection_status,'in_sample_fullfit_metrics_not_test':dev_metrics,
  'n_400':400,'baseline_A_REVOIR_metrics':legacy_ambiguity_stats,
  'review_baseline_comparison':'Voir predictions_developpement.csv: decision_status ancien et operational_gate V4.1',
 })
 csv_out(run/'03_test_reel_23'/'predictions_sans_labels.csv',real_preds['test'])
 csv_out(run/'04_validation_historique_30'/'comparaison_labels_historiques.csv',histor)
 csv_out(run/'04_validation_historique_30'/'matrice_confusion_historique.csv',hcm)
 csv_out(run/'04_validation_historique_30'/'performance_par_classe.csv',hby)
 json_out(run/'04_validation_historique_30'/'rapport_accord_historique.json',hmet)
 # M3 reçoit des MÉTADONNÉES aux seules dates effectivement observées.
 m3=real_preds['test'][['topic_id','cutoff','classification','score_orientation_non_calibre',
                        'decision_status','profil_temporel','n_countries','qa_signal','operational_gate',
                        'risque_ambiguite_synthetique_non_calibre']].rename(columns={
   'cutoff':'as_of_month','classification':'m2_classification',
   'score_orientation_non_calibre':'m2_orientation_score_non_calibre',
   'decision_status':'m2_decision_status','profil_temporel':'m2_profil_temporel',
   'risque_ambiguite_synthetique_non_calibre':'m2_ambiguity_score_synth_non_calibre'})
 m3.insert(1,'m2_run_id',rid)
 m3['m2_score_is_probability']=False
 csv_out(run/'05_interface_m3'/'EXEMPLE_SEULEMENT_m2_test_23_asof_2026_10.csv',m3)
 doc={
  'status':'V41_DEV_COMPLETED_HOLDOUT_UNOPENED','run_id':rid,
  'base_model':'KMeans_K2_hist_94m','train_real_topics':94,
  'test_real_topics':23,'historical_label_topics':30,
  'train_test_val_disjoint':True,'reserved_200_opened':False,
  'ambiguity_detector_training':'400 synthetic dev, 40 indeterminate; 5fold OOF threshold',
  'threshold':selected,'oof':selected_oof,
  'synthetic_dev_binary_accuracy_not_external':dev_metrics['binary_accuracy_on_clear_including_reviewed'],
  'synthetic_dev_fn':dev_metrics['FN_tendance'],'synthetic_dev_fp':dev_metrics['FP_tendance'],
  'dev_gate_metrics_fullfit_not_independent':dev_metrics,
  'historical_accuracy_agreement_not_independent':hmet['accuracy_agreement_with_provisional_reference'],
  'historical_matrix':hmet['confusion_true_rows_predicted_columns'],
  'qa_warning':'Synthétique conçu pour éprouver l’algorithme; pas validation commerciale ni probabilité réelle',
  'm3_warning':'Ne jamais utiliser cette sortie d’octobre 2026 pour les prévisions des mois historiques antérieurs',
  'real_independent_accuracy':None,
  'model_sha256':shasum(model_path),
  'created_utc':datetime.now(timezone.utc).isoformat(),
 }
 json_out(run/'rapport_v41.json',doc)
 print(json.dumps({'status':doc['status'],'output':str(run),'model_sha256':doc['model_sha256'],
                   'train':94,'test':23,'historical_validation':30,
                   'k':2,'ambiguity_oof':selected_oof,'threshold':selected,
                   'dev_synth_binary':{'accuracy':dev_metrics['binary_accuracy_on_clear_including_reviewed'],
                                       'FN':dev_metrics['FN_tendance'],'FP':dev_metrics['FP_tendance'],
                                       'indeterminate_recall_fullfit_not_independent':dev_metrics['indeterminate_recall_gate'],
                                       'false_review_clear_fullfit_not_independent':dev_metrics['false_review_rate_clear']},
                   'historical_accuracy_agreement':hmet['accuracy_agreement_with_provisional_reference'],
                   'reserved_200_opened':False},ensure_ascii=False,indent=2))


def freeze(args):
 rid=valid_id(args.run_id)
 artifact,mp=load_artifact(rid)
 summary_path=RUNS/rid/'rapport_v41.json'
 report=json.loads(summary_path.read_text(encoding='utf-8'))
 if report['reserved_200_opened']:raise ValueError('Etat incohérent')
 dev_report=json.loads((RUNS/rid/'02_developpement_synth_400'/'rapport_dev.json').read_text(encoding='utf-8'))
 if dev_report['threshold_selection_status']!='CRITERES_DEV_ATTEINTS':
  raise RuntimeError('Gel interdit: objectifs de revue DEV non atteints. Revoir la politique AVANT d’ouvrir la réserve.')
 if dev_report['in_sample_fullfit_metrics_not_test']['binary_f1_macro_on_clear']<.95:
  raise RuntimeError('Gel interdit: F1 synthétique DEV en dessous de 95 %.')
 ensure_synthetic_source()
 out=RUNS/rid/'GEL_AVANT_RESERVE.json'
 if out.exists():raise FileExistsError('Gel déjà existant')
 json_out(out,{'run_id':rid,'model_sha256':shasum(mp),
               'synth_manifest_sha256':shasum(SYN/'manifest_sha256.json'),
               'project_code_sha256':shasum(Path(__file__)),
               'selection_threshold':artifact['ambiguity_threshold'],
               'date_utc':datetime.now(timezone.utc).isoformat(),
               'interpretation':'Empêche refit et modification de code avant le test synthétique réservé; ne constitue pas validation métier'})
 print(json.dumps({'status':'MODEL_FROZEN_FOR_HOLDOUT','path':str(out)},ensure_ascii=False,indent=2))


def final(args):
 if not args.confirm_open_reserve:raise ValueError('Ajouter --confirm-open-reserve après revue des résultats DEV')
 rid=valid_id(args.run_id); run=RUNS/rid
 artifact,mp=load_artifact(rid)
 gelpath=run/'GEL_AVANT_RESERVE.json'
 if not gelpath.is_file():raise ValueError('Geler le candidat avant de consulter les 200 réservés')
 gel=json.loads(gelpath.read_text(encoding='utf-8'))
 if gel['model_sha256']!=shasum(mp) or gel['project_code_sha256']!=shasum(Path(__file__)):
  raise ValueError('Code ou modèle modifié depuis gel')
 if gel['synth_manifest_sha256']!=shasum(SYN/'manifest_sha256.json'):
  raise ValueError('Jeu synthétique modifié depuis gel')
 ensure_synthetic_source(scope='all')
 dest=run/'06_reserve_synthetique_200'
 if dest.exists():raise FileExistsError(f'Test final déjà réalisé : {dest}')
 series,labels,scenarios=synth_paths('reserve')
 raw=read_series(series,True)
 pred,aud=predict_all(artifact['classifier'],artifact['ambiguity_detector'],artifact['ambiguity_threshold'],raw)
 lab=pd.read_csv(labels,encoding='utf-8-sig')
 if len(lab)!=200 or set(lab.topic_id)!=set(pred.topic_id):raise ValueError('Labels réserve incohérents')
 joined=pred.merge(lab[['topic_id','label']],on='topic_id',validate='one_to_one')
 joined=joined.merge(pd.read_csv(scenarios,usecols=['topic_id','scenario_family']),on='topic_id',validate='one_to_one')
 sc=scores(joined)
 by_family=joined.groupby('scenario_family').apply(lambda d:pd.Series({
  'n':len(d),'n_operationally_reviewed':int(d.operational_gate.ne('CLASSIFICATION_EXPLOITABLE_SOUS_RESERVE_VALIDATION_METIER').sum()),
  'correct_binary_if_labeled':float((d.classification==d.label).mean()) if d.label.iloc[0]!='indetermine' else np.nan
 }),include_groups=False).reset_index()
 dest.mkdir(parents=True,exist_ok=False)
 csv_out(dest/'predictions_et_labels_reserve.csv',joined)
 csv_out(dest/'performance_par_famille.csv',by_family)
 cm=confusion_matrix(joined.loc[joined.label.isin(CLASS_ORDER),'label'],
                    joined.loc[joined.label.isin(CLASS_ORDER),'classification'],labels=CLASS_ORDER)
 csv_out(dest/'matrice_confusion_buzz_tendance.csv',pd.DataFrame(cm,index=['vrai_buzz','vrai_tendance'],columns=['predit_buzz','predit_tendance']))
 targets={'f1_macro_synth_ge_095':bool(sc['binary_f1_macro_on_clear']>=.95),
          'rappel_tendance_synth_ge_095':bool((cm[1,1]/max(cm[1].sum(),1))>=.95),
          'indetermines_signales_ge_080':bool(sc['indeterminate_recall_gate'] is not None and sc['indeterminate_recall_gate']>=.8),
          'revues_injustifiees_sur_clairs_le_020':bool(sc['false_review_rate_clear']<=.2)}
 doc={'status':'FINAL_SYNTHETIC_HOLDOUT_COMPLETED','metrics':sc,'targets':targets,
      'all_targets_passed':bool(all(targets.values())),
      'not_real_world_validation':True,'holdout_200_not_used_for_training_or_selection':True,
      'model_sha256':shasum(mp),'date_utc':datetime.now(timezone.utc).isoformat()}
 json_out(dest/'rapport_final_synthetique_200.json',doc)
 print(json.dumps(doc,ensure_ascii=False,indent=2))


def predict(args):
 rid=valid_id(args.run_id)
 artifact,mp=load_artifact(rid)
 dest=args.out.resolve()
 if dest.exists():raise FileExistsError(f'Refus écrasement: {dest}')
 raw=read_series(args.input,synthetic=False)
 f,a=extract_features(raw)
 if not f.empty:
  p,a=predict_all(artifact['classifier'],artifact['ambiguity_detector'],artifact['ambiguity_threshold'],raw)
 else:
  p=pd.DataFrame(columns=['topic_id','cutoff','classification','operational_gate','qa_signal'])
 missing=a.loc[~a.topic_id.isin(p.topic_id)].copy()
 if len(missing):
  missing['classification']=pd.NA
  missing['operational_gate']='ABSTENTION_QUALITE'
  missing['qa_signal']='HISTORIQUE_INSUFFISANT_OU_INCOMPLET'
  missing['decision_status']='NON_CLASSIFIABLE'
  missing['score_orientation_non_calibre']=np.nan
  missing['risque_ambiguite_synthetique_non_calibre']=np.nan
  p=pd.concat([p,missing],ignore_index=True,sort=False)
 if len(p)!=raw.topic_id.nunique():
  raise ValueError('Incohérence: un concept a disparu de la sortie')
 dest.mkdir(parents=True,exist_ok=False)
 csv_out(dest/'predictions_v41.csv',p)
 csv_out(dest/'audit_inference.csv',a)
 json_out(dest/'provenance.json',{'model_sha256':shasum(mp),'input_sha256':shasum(args.input),
                                'score_synthetic_not_real_probability':True,
                                'n_topics_input':int(raw.topic_id.nunique()),
                                'n_topics_abstained_no_history':int(len(missing)),
                                'unseen_topics_may_have_no_model_history':True})
 print(json.dumps({'status':'PREDICTED','topics':len(p),'abstention_historique':len(missing),'result':str(dest)},ensure_ascii=False,indent=2))


def main():
 ap=argparse.ArgumentParser(description=__doc__)
 sp=ap.add_subparsers(dest='command',required=True)
 for command in ('develop','freeze','final','predict'):
  p=sp.add_parser(command)
  p.add_argument('--run-id',default='v41_dev_001')
  if command=='final':p.add_argument('--confirm-open-reserve',action='store_true')
  if command=='predict':
   p.add_argument('--input',required=True,type=Path)
   p.add_argument('--out',required=True,type=Path)
 args=ap.parse_args()
 {'develop':develop,'freeze':freeze,'final':final,'predict':predict}[args.command](args)

if __name__=='__main__':main()
