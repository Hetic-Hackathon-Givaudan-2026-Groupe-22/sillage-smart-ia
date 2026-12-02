#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SILLAGE M2 — ajout TRAIN exclusif de vraies ambiguites futures, sans modifier les sources.

prepare : cree 32 nouveaux concepts (12 032 points) et une VUE concatenee
          train reel 94 + synth TRAIN 32, sans alterer le fichier TRAIN d'origine.
develop : compare le detecteur existant a celui enrichi, avec KMeans K=2
          toujours ajuste UNIQUEMENT sur les 94 concepts reels.
predict : inference d'un modele enrichi sur un CSV conforme, sans refit.

Les 200 scenarios reserves ne sont JAMAIS lus par ce programme.
"""
from __future__ import annotations
import argparse
import ast
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.metrics import f1_score, confusion_matrix

THIS = Path(__file__).resolve().parent
V4 = THIS.parents[1]  # SILLAGE_M2_V4
V42 = V4 / 'v42'
sys.path.insert(0, str(V42))
import run_v42 as v42
v41 = v42.v41

DATA = THIS / 'datasets'
RUNS = THIS / 'runs'
SEED = 274182
N_NEW = 32
MARKETS = ['FR','US','JP','KR']
MONTHS = pd.date_range('2019-01-01', periods=94, freq='MS').strftime('%Y-%m-%d').tolist()
FUTURE = pd.date_range('2026-11-01', periods=12, freq='MS').strftime('%Y-%m-%d').tolist()
FAMILY = 'futur_non_identifiable_prefixe_emergent'
CLEAR = 'CLASSIFICATION_EXPLOITABLE_SOUS_RESERVE_VALIDATION_METIER'

def sha256(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for c in iter(lambda:f.read(1024*1024),b''): h.update(c)
    return h.hexdigest()

def csv_save(p,d):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8-sig',newline='') as f: d.to_csv(f,index=False)

def json_save(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf-8') as f: json.dump(obj,f,ensure_ascii=False,indent=2,allow_nan=False)

def checks_old_families():
    """Ne regarde que le CODE du generateur historique et les scenarios DEV.
       Aucun fichier ou label RESERVE n'est ouvert.
    """
    generator=v41.SYN.parent/'generator'/'generer_base_synthetique.py'
    names=set()
    if generator.is_file():
        tree=ast.parse(generator.read_text(encoding='utf-8'))
        for node in tree.body:
            if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='FAMILIES' for t in node.targets):
                names={row[0] for row in ast.literal_eval(node.value)}
    if not names: raise RuntimeError('Liste des familles de validation introuvable dans le generateur historique')
    if FAMILY in names: raise RuntimeError('Famille deja presente dans les scenarios de validation')
    return names

def clean_ranges(raw):
    d=v41.normalize_input(raw,reject_synthetic=False)
    if not d.groupby(['topic_id','country_iso2']).size().eq(94).all():
        raise ValueError('Chaque serie doit contenir 94 mois')
    if sorted(d.date.dt.strftime('%Y-%m-%d').unique().tolist()) != MONTHS:
        raise ValueError('Dates non conformes aux 94 mois de reference')
    return d

def generate_32(real_train:pd.DataFrame):
    """Ambiguite vraie : prefixe observe IDENTIQUE pour deux futurs opposes.
    Ni saisons ni opposition pays, contrairement aux exemples de validation historiques.
    Le label indetermine est defini par cette indistinguabilite au cutoff.
    """
    rng=np.random.default_rng(SEED)
    reference=v41.ambiguity_indicators(v41.normalize_input(real_train))
    med_peak=reference.median_peak_index.to_numpy(float)
    sensible=med_peak[med_peak>=10]
    if len(sensible)<8: sensible=np.maximum(med_peak,10)
    q45,q85=np.quantile(sensible,[.45,.85])
    low=float(np.clip(q45,12,65)); high=float(np.clip(q85,low+1,85))
    if high<=low:high=low+5
    obs=[]; alternatives=[]; info=[]
    for i in range(N_NEW):
        topic=f'syn_train_futurefork_{i+1:04d}'
        emergence=[3,5,8,11][i%4]
        # Chaque concept est visible pendant 94 mois, mais emerge seulement a la fin.
        target=float(rng.uniform(low,high))
        core=np.zeros(94,dtype=float)
        base=rng.uniform(.25,2.1,94)
        base[rng.random(94)<rng.uniform(.20,.42)]=0
        core[:]=base
        # Progression recente, non saisonniere, sans annotation de volume de ventes.
        ramp=np.linspace(.13,1.0,emergence)**rng.uniform(.7,1.8)
        core[-emergence:]+=target*ramp
        # Une meme trajectoire observee autorise exactement deux continuations.
        for country in MARKETS:
            mult=float(rng.uniform(.76,1.21))
            white=rng.normal(0,.65,94)
            observed=np.maximum(core*mult+white,0)
            detected=float(rng.uniform(.65,1.45))
            observed=np.where(observed<detected,0,np.round(observed,1))
            observed=np.clip(observed,0,100)
            if observed[-1]<3:raise AssertionError('Signal recent artificiellement efface')
            initial=float(observed[-1]); plateau=float(np.mean(observed[-min(emergence,4):]))
            # Le futur n'est jamais donne au classificateur ni au detecteur.
            for m,(date,val) in enumerate(zip(MONTHS,observed)):
                obs.append({'topic_id':topic,'country_iso2':country,'period_start':date,
                            'value':float(val),'normalization_scope_id':f'SYNTH_TRAIN_FORK:{topic}:{country}',
                            'source':'SILLAGE_SYNTH_TRAIN_FUTURE_FORK_V1','source_url':'',
                            'query_original':f'SYNTHETIC_TRAIN_ONLY:{topic}',
                            'batch_id':'SILLAGE_M2_TRAIN_AUG_V1','is_synthetic':True,
                            'data_status':'SYNTH_TRAIN_ONLY'})
            for future_type in ('chute','maintien'):
                for t,date in enumerate(FUTURE,1):
                    if future_type=='chute':
                        val=max(0.,initial*np.exp(-t/rng.uniform(1.7,3.8))+rng.uniform(0.,1.2))
                    else:
                        val=max(0.,plateau*(.80+.20*(1-np.exp(-t/3)))+rng.uniform(0.,1.5))
                    alternatives.append({'topic_id':topic,'country_iso2':country,
                                         'future_branch':future_type,'period_start':date,
                                         'value':float(np.round(np.clip(val,0,100),1)),
                                         'allowed_as_model_input':False})
        info.append({'topic_id':topic,'label':'indetermine','scenario_family':FAMILY,
                     'emergence_last_months':emergence,'future_branches':'chute|maintien',
                     'label_justification':'deux_futurs_opposes_compatibles_avec_prefixe_identique',
                     'generator_seed':SEED,'is_synthetic':True,'split':'TRAIN_ONLY'})
    return pd.DataFrame(obs),pd.DataFrame(info),pd.DataFrame(alternatives)

def prepare(dataset_id):
    dataset_id=v41.valid_id(dataset_id)
    target=DATA/dataset_id
    if target.exists():raise FileExistsError(f'Jeu deja cree: {target}')
    v41.legacy.manifest_hashes(v41.legacy.COPIED_ARCHIVE)
    v41.legacy.verify_topic_disjoint()
    old_families=checks_old_families()
    real,real_path=v41.legacy.read_split('train',with_labels=False)
    if set(real.topic_id)==set():raise ValueError('TRAIN reel vide')
    if real.topic_id.nunique()!=94 or len(real)!=38070:raise ValueError('TRAIN reel inattendu')
    v41.ensure_synthetic_source('developpement')
    _,old_label_path,old_scenarios_path=v41.synth_paths('developpement')
    old_scenarios=pd.read_csv(old_scenarios_path,usecols=['topic_id','scenario_family'])
    if FAMILY in set(old_scenarios.scenario_family):raise ValueError('Nouvelle famille deja dans DEV')
    obs,labels,future=generate_32(real)
    # Ce test ne lit jamais les identifiants de la RESERVE.
    forbidden_ids=set(real.topic_id)|set(old_scenarios.topic_id)
    if forbidden_ids & set(obs.topic_id):raise ValueError('ID deja utilise par TRAIN ou DEV')
    if len(obs)!=N_NEW*4*94 or obs.topic_id.nunique()!=N_NEW:raise ValueError('Dimensions nouvelles incorrectes')
    clean_ranges(obs)
    if not obs.is_synthetic.eq(True).all():raise ValueError('Marquage synth invalide')
    if labels.label.ne('indetermine').any():raise ValueError('Classes nouvelles invalides')
    # Base combinee archivale : respecte les colonnes d'origine et TAG chaque ligne.
    view_real=real.copy()
    view_real['dataset_role']='TRAIN_REAL_94_UNCHANGED'
    view_amb=obs.copy()
    view_amb['split']='TRAIN_UNLABELED'
    view_amb['dataset_role']='TRAIN_SYNTH_AMBIGUITY_ADDITIONAL'
    combo=pd.concat([view_real,view_amb],ignore_index=True,sort=False)
    if any(c in combo for c in ('label','reference_label')):raise ValueError('Label dans le CSV de TRAIN')
    if combo[['topic_id','country_iso2','period_start']].duplicated().any():raise ValueError('Doublons')
    if (combo.topic_id.nunique(),len(combo))!=(94+N_NEW,38070+len(obs)):
        raise ValueError('Donnees perdues lors de la combinaison')
    real_fraction=len(real)/len(combo)
    if real_fraction<=.5:raise ValueError('Moins de 50 pourcent de lignes reelles')
    target.mkdir(parents=True,exist_ok=False)
    names={
      'new_observations':target/'synthetic_ambiguities_train_only.csv',
      'labels':target/'labels_ambiguite_train_only.csv',
      'futures':target/'futurs_contrefactuels_AUDIT_SEULEMENT.csv',
      'combined':target/'VUE_TRAIN_REEL_94_PLUS_SYNTH_32.csv',
    }
    csv_save(names['new_observations'],obs)
    csv_save(names['labels'],labels)
    csv_save(names['futures'],future)
    csv_save(names['combined'],combo)
    summary={
      'status':'TRAIN_AUGMENTATION_PREPARED_NO_OLD_FILES_CHANGED',
      'root':str(target),'real_train_topics':94,'real_train_rows':len(real),
      'new_synthetic_ambiguous_topics':N_NEW,'new_synthetic_rows':len(obs),
      'combined_topics':int(combo.topic_id.nunique()),'combined_rows':len(combo),
      'fraction_real_rows_in_combined':round(real_fraction,6),
      'future_alternative_rows_kept_out_of_training':len(future),
      'distinct_scenario_family':FAMILY,'historic_generator_families':sorted(old_families),
      'old_test_rows_changed':0,'old_validation_rows_changed':0,
      'reserve_200_opened':False,'original_real_train_sha256':sha256(real_path),
      'hashes_new_files':{k:sha256(p) for k,p in names.items()},
      'scientific_limits':['Les labels artificiels ne sont pas une verite metier reelle',
       'La part de donnees reelles majoritaire concerne les lignes de la VUE combinee',
       'KMeans apprend exclusivement sur 94 reels; le detecteur supervise apprend sur des exemples synthetiques',
       'Famille generateur differente de toutes les familles de validation V1, mais aucune garantie de generalisation a un generateur inedit'],
      'created_utc':datetime.now(timezone.utc).isoformat(),
    }
    json_save(target/'manifest_aug_train.json',summary)
    print(json.dumps({k:summary[k] for k in ('status','root','real_train_rows','new_synthetic_rows','combined_rows','fraction_real_rows_in_combined','new_synthetic_ambiguous_topics','reserve_200_opened')},indent=2,ensure_ascii=False))


def old_variant_frames(classifier,train_raw):
    v41.ensure_synthetic_source('developpement')
    pseries,plabels,_=v41.synth_paths('developpement')
    dev_raw=v41.read_series(pseries,True)
    labels=pd.read_csv(plabels,encoding='utf-8-sig')[['topic_id','label']]
    orig=v42.dataset_row_metadata(v42.notes(dev_raw,classifier),labels,'original_dev')
    muted=v42.make_attenuated(dev_raw,v41.ambiguity_indicators(train_raw))
    atten=v42.dataset_row_metadata(v42.notes(muted,classifier),labels,'attenue_dev')
    erased=(atten.frac_zeros>=.95)|((atten.median_peak_index<10)&(atten.median_dynamic_range<3))
    atten=atten.loc[~erased].copy()
    if len(atten)<200:raise ValueError('Attenuation excessive')
    ref=pd.concat([orig,atten],ignore_index=True)
    if len(set(ref.topic_id))!=400:raise ValueError('Groupes DEV inattendus')
    return ref,pseries,plabels

def crossval(reference,augmented):
    """Même 5 folds pour BASE et ENRICHI ; 32 nouveaux exemples = TRAIN dans chaque fold.
    L'OOF reste strictement sur les 400 sujets DEV historiques. Aucun indice du TEST réel.
    """
    groups=reference.topic_id.to_numpy(str)
    y=reference.label.eq('indetermine').to_numpy(int)
    X=reference[v41.AMBIGUITY_FEATURES].to_numpy(float)
    xa=augmented[v41.AMBIGUITY_FEATURES].to_numpy(float)
    ya=np.ones(len(augmented),dtype=int)
    if not np.isfinite(X).all() or not np.isfinite(xa).all():raise ValueError('Caracteristiques non finies')
    folds=StratifiedGroupKFold(n_splits=5,shuffle=True,random_state=42)
    out={m:np.full(len(reference),np.nan,dtype=float) for m in ['reference','enrichi']}
    for tr,va in folds.split(X,y,groups):
        if set(groups[tr]) & set(groups[va]):raise ValueError('Fuite entre variantes')
        for name in out:
            xt=X[tr] if name=='reference' else np.vstack([X[tr],xa])
            yt=y[tr] if name=='reference' else np.concatenate([y[tr],ya])
            det=v41.make_detector().fit(xt,yt)
            out[name][va]=det.predict_proba(X[va])[:,1]
    base=reference.base_review.to_numpy(bool)
    per={}; scores=pd.DataFrame({'topic_id':reference.topic_id,'variant':reference.variant,'label':reference.label})
    for name,p in out.items():
        if not np.isfinite(p).all():raise ValueError('OOF incomplet')
        selection,_,status=v41.choose_threshold(y.astype(bool),p,base)
        flags=(p>=selection['threshold'])|base
        per[name]={
           'threshold':selection['threshold'],'threshold_status':status,
           'overall':v42.performance(reference,flags),
           'by_variant':{tag:v42.performance(d,flags[d.index]) for tag,d in reference.groupby('variant')},
           'ambiguous_detector_only_recall':float((p[y==1]>=selection['threshold']).mean()),
           'clear_detector_only_false_review':float((p[y==0]>=selection['threshold']).mean()),
        }
        scores[f'{name}_oof_risk']=p
        scores[f'{name}_review_oof']=flags
    return per,scores

def develop(dataset_id,run_id):
    dataset_id=v41.valid_id(dataset_id)
    rid=v41.valid_id(run_id)
    dest=RUNS/rid
    if dest.exists():raise FileExistsError(f'Run existe deja: {dest}')
    base=DATA/dataset_id
    manifest_path=base/'manifest_aug_train.json'
    if not manifest_path.is_file():raise FileNotFoundError(manifest_path)
    manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
    for name,expected in manifest['hashes_new_files'].items():
        rel={'new_observations':'synthetic_ambiguities_train_only.csv',
             'labels':'labels_ambiguite_train_only.csv',
             'futures':'futurs_contrefactuels_AUDIT_SEULEMENT.csv',
             'combined':'VUE_TRAIN_REEL_94_PLUS_SYNTH_32.csv'}[name]
        if sha256(base/rel)!=expected: raise ValueError(f'Augmentation modifiee: {rel}')
    v41.legacy.manifest_hashes(v41.legacy.COPIED_ARCHIVE)
    v41.legacy.verify_topic_disjoint()
    real,real_path=v41.legacy.read_split('train',with_labels=False)
    if sha256(real_path)!=manifest['original_real_train_sha256']:
        raise ValueError('TRAIN reel a change depuis prepare')
    real_raw=v41.normalize_input(real)
    real_features,_=v41.extract_features(real_raw)
    if len(real_features)!=94:raise ValueError('TRAIN != 94')
    classifier=v41.fit_k2(real_features)
    new_raw=v41.read_series(base/'synthetic_ambiguities_train_only.csv',True)
    labels=pd.read_csv(base/'labels_ambiguite_train_only.csv',encoding='utf-8-sig')
    if len(set(new_raw.topic_id))!=32 or set(new_raw.topic_id)!=set(labels.topic_id):
        raise ValueError('Nombre ou ID augmentes incorrects')
    new=v42.dataset_row_metadata(v42.notes(new_raw,classifier),labels,'nouvelle_ambiguite_train')
    if len(new)!=32 or not new.label.eq('indetermine').all():raise ValueError('Labels nouveaux incorrects')
    reference,pdev,plab=old_variant_frames(classifier,real_raw)
    cv,scores=crossval(reference,new)
    chosen=cv['enrichi']['threshold']
    Xbase=reference[v41.AMBIGUITY_FEATURES].to_numpy(float)
    ybase=reference.label.eq('indetermine').astype(int).to_numpy()
    Xnew=new[v41.AMBIGUITY_FEATURES].to_numpy(float)
    detector=v41.make_detector().fit(np.vstack([Xbase,Xnew]),np.concatenate([ybase,np.ones(len(Xnew),dtype=int)]))
    real_predictions,_=v41.predict_all(classifier,detector,chosen,real_raw)
    # Pas de lecture TEST ni VALIDATION ni RESERVE dans develop().
    quality_counts=real_predictions.operational_gate.value_counts().to_dict()
    dev_orig=reference.loc[reference.variant.eq('original_dev')]
    clear=dev_orig.loc[dev_orig.label.isin(('buzz','tendance'))]
    cm=confusion_matrix(clear.label,clear.classification,labels=['buzz','tendance'])
    f1=f1_score(clear.label,clear.classification,labels=['buzz','tendance'],average='macro')
    train_ids=sorted(set(real.topic_id))
    new_ids=sorted(set(new.topic_id))
    if set(train_ids)&set(new_ids):raise ValueError('IDs partages')
    dest.mkdir(parents=True,exist_ok=False)
    mod_path=dest/'01_models'/'modele_k2_ambiguite_aug_train.joblib'
    mod_path.parent.mkdir(parents=True,exist_ok=True)
    artifact={
     'classifier':classifier,'ambiguity_detector':detector,'ambiguity_threshold':chosen,
     'train_real_topics':train_ids,'train_synthetic_ambiguity_topics':new_ids,
     'k':2,'fit_cutoff':'2026-10',
     'policy':'k2_train_reel_94_plus_detecteur_synth_dev400_attenue_et_32_nouveaux_train',
     'train_sha256':sha256(real_path),'synthetic_aug_sha256':sha256(base/'synthetic_ambiguities_train_only.csv'),
     'dev_sha256':sha256(pdev), 'code_sha256':sha256(Path(__file__)),
     'score_is_calibrated_probability':False,
    }
    joblib.dump(artifact,mod_path)
    csv_save(dest/'02_comparaison_dev_OOF'/'detail_comparaison_meme_folds.csv',scores)
    csv_save(dest/'03_train_reel_94'/'predictions_qualite_sur_train_interne.csv',real_predictions)
    summary={
      'status':'TRAIN_ENRICHI_TERMINE_SANS_RESERVE',
      'model_path':str(mod_path),'model_sha256':sha256(mod_path),
      'classif_KMeans_entraine_sur_reel':94,
      'detecteur_exemples_400_dev_plus_attenues_plus_32_ambigu_train':len(reference)+len(new),
      'new_train_ambiguous_topics':32,
      'aucun_reentraînement_sur_test_23':True,'validation_30_labels_utilises':False,
      'reserve_200_opened':False,
      'fraction_lignes_reelles_dans_vue_train_mixte':manifest['fraction_real_rows_in_combined'],
      'comparaison_cv_dev_selection_seuil_NON_INDEPENDANTE':cv,
      'train_reel_94_gates_diagnostic_counts':quality_counts,
      'classif_f1_sur_dev_synthetique_original_NON_FINAL':float(f1),
      'classif_cm_dev_synthetique_original':cm.tolist(),
      'warning':('Les 32 exemples entraînent uniquement le détecteur, pas KMeans. '
                 'Le détecteur reste supervisé exclusivement par des scénarios synthétiques. '
                 'Les OOF de développement sélectionnent aussi le seuil, donc pas de validation externe.'),
    }
    json_save(dest/'rapport_entraînement_aug.json',summary)
    print(json.dumps({'status':summary['status'],'output':str(dest),
       'train_reel_topics':94,'ajout_ambigu_train':32,
       'fraction_lignes_reelles_vue_combinee':manifest['fraction_real_rows_in_combined'],
       'comparaison_DEV_OOF':cv,'gates_train_reel':quality_counts,
       'reserve_200_opened':False},ensure_ascii=False,indent=2))

def predict(run_id,input_path,out):
    rid=v41.valid_id(run_id)
    model_path=RUNS/rid/'01_models'/'modele_k2_ambiguite_aug_train.joblib'
    if not model_path.is_file():raise FileNotFoundError(model_path)
    if out.exists():raise FileExistsError(out)
    artifact=joblib.load(model_path)
    raw=v41.read_series(input_path,synthetic=False)
    f,a=v41.extract_features(raw)
    qualified=set(f.topic_id)
    if qualified:
        eligible=raw[raw.topic_id.isin(qualified)]
        result,_=v41.predict_all(artifact['classifier'],artifact['ambiguity_detector'],artifact['ambiguity_threshold'],eligible)
    else:
        result=pd.DataFrame(columns=['topic_id','classification','operational_gate','qa_signal'])
    missing=sorted(set(raw.topic_id)-qualified)
    if missing:
        extra=pd.DataFrame({'topic_id':missing,'classification':[None]*len(missing),
                            'qa_signal':['HISTORIQUE_INSUFFISANT']*len(missing),
                            'operational_gate':['ABSTENTION_QUALITE']*len(missing)})
        result=pd.concat([result,extra],ignore_index=True,sort=False)
    if result.topic_id.nunique()!=raw.topic_id.nunique():raise RuntimeError('Concepts disparus')
    result['m2_version']='V42_K2_AMBIGUITE_TRAIN_ADD_32_NON_FINAL'
    out.mkdir(parents=True,exist_ok=False)
    csv_save(out/'predictions_m2.csv',result)
    json_save(out/'provenance.json',{'model_sha256':sha256(model_path),
               'input_sha256':sha256(input_path),'scores_non_calibres':True})
    print(json.dumps({'status':'PREDICTED','output':str(out),'topics':len(result)},ensure_ascii=False))

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest='command',required=True)
    p=sub.add_parser('prepare');p.add_argument('--dataset-id',default='train_ambig_futur_v1')
    p=sub.add_parser('develop');p.add_argument('--dataset-id',default='train_ambig_futur_v1');p.add_argument('--run-id',default='v42_aug_001')
    p=sub.add_parser('predict');p.add_argument('--run-id',default='v42_aug_001');p.add_argument('--input',required=True,type=Path);p.add_argument('--out',required=True,type=Path)
    args=ap.parse_args()
    if args.command=='prepare':prepare(args.dataset_id)
    elif args.command=='develop':develop(args.dataset_id,args.run_id)
    else:predict(args.run_id,args.input,args.out)

if __name__=='__main__':main()
