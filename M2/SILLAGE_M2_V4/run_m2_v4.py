#!/usr/bin/env python3
"""CLI SILLAGE M2 V4 — init / train / evaluate / all / predict / evaluate-external.

Utiliser depuis n'importe quel répertoire :
  py -3.12 SILLAGE_M2_V4/run_m2_v4.py init
  py -3.12 SILLAGE_M2_V4/run_m2_v4.py all --run-id essai_001
Aucune mutation/suppression des sources ou des anciennes versions.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import platform
import re
import shutil
import sys
from datetime import datetime, timezone

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.metrics import (accuracy_score, balanced_accuracy_score, classification_report,
                             confusion_matrix, f1_score, precision_recall_fscore_support)
from src.m2_model import (CLASSES, FEATURE_COLUMNS, POLICY_VERSION, M2V4,
                          extract_features, normalize_input)

HERE = Path(__file__).resolve().parent
GIVAUDAN = HERE.parent
DEFAULT_ARCHIVE = GIVAUDAN / 'SILLAGE_M2_V32_BASES_FIGEES_GT150_20261201'
COPIED_ARCHIVE = HERE / 'data' / 'GT150_V32_FIGE'
SPLITS = {
    'train': '02_SPLITS/TRAIN_94_CONCEPTS_SANS_LABEL.csv',
    'test': '02_SPLITS/TEST_23_CONCEPTS_SANS_LABEL.csv',
    'validation': '02_SPLITS/VALIDATION_30_CONCEPTS_LABELS_HISTORIQUES.csv',
}
EXPECTED = {'train': (94, 38070), 'test': (23, 10058), 'validation': (30, 11656)}
RUNS = HERE / 'runs'


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda: f.read(1024 * 1024), b''):
            h.update(b)
    return h.hexdigest()


def save_json(path: Path, obj):
    # Pas de remplacement silencieux de fichiers créés précédemment.
    with path.open('x', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, allow_nan=False)


def save_csv(path: Path, df: pd.DataFrame):
    with path.open('x', encoding='utf-8-sig', newline='') as f:
        df.to_csv(f, index=False)


def manifest_hashes(archive: Path) -> dict:
    p = archive / '03_AUDIT/MANIFEST_SHA256.json'
    if not p.is_file():
        raise FileNotFoundError(f'Manifest source introuvable: {p}')
    obj = json.loads(p.read_text(encoding='utf-8'))
    hashes = {k.replace('\\','/'): v for k, v in obj['files_sha256'].items()}
    for relative, expected in hashes.items():
        f = archive / relative
        if not f.is_file():
            raise FileNotFoundError(f'Fichier manquant dans les sources figées: {f}')
        if sha256(f) != expected:
            raise ValueError(f'Empreinte SHA-256 NON CONFORME: {f}')
    return obj


def init_data(args):
    source = args.from_archive.resolve()
    dest = COPIED_ARCHIVE
    if dest.exists():
        raise FileExistsError(f'Archives V4 déjà initialisées. Refus écrasement: {dest}')
    if not source.is_dir():
        raise FileNotFoundError(f'Archive V3.2 introuvable: {source}')
    old = manifest_hashes(source)
    # Conserver TOUTE l'archive, y compris la base maître, l'index, les 3 splits
    # et les copies brutes des sources. Les anciens fichiers ne sont jamais touchés.
    shutil.copytree(source, dest)
    new = manifest_hashes(dest)
    if old['files_sha256'] != new['files_sha256']:
        raise ValueError('Les empreintes source et copie diffèrent')
    if sha256(source/'03_AUDIT/MANIFEST_SHA256.json') != sha256(dest/'03_AUDIT/MANIFEST_SHA256.json'):
        raise ValueError('Le manifest source a été modifié pendant la copie')
    # Ce manifest additionnel est dans config, pas dans les données gelées.
    save_json(HERE/'config'/'source_import.json', {
        'imported_utc': datetime.now(timezone.utc).isoformat(),
        'original': str(source), 'local_copy': str(dest),
        'original_manifest_sha256': sha256(source/'03_AUDIT/MANIFEST_SHA256.json'),
        'verified_files': len(old['files_sha256']), 'source_unchanged': True,
        'note': 'Aucun fichier historique supprimé ou écrasé.'})
    print(json.dumps({'status':'INIT_OK', 'source':str(source),
                      'copy':str(dest), 'verified_files':len(old['files_sha256'])},
                     indent=2, ensure_ascii=False))


def read_split(which: str, *, with_labels: bool = False):
    manifest_hashes(COPIED_ARCHIVE)
    p = COPIED_ARCHIVE / SPLITS[which]
    d = pd.read_csv(p, encoding='utf-8-sig', low_memory=False,
                    usecols=None if with_labels else lambda col: col not in ('reference_label','label'))
    n_topics, n_rows = EXPECTED[which]
    if (d.topic_id.nunique(),len(d)) != (n_topics,n_rows):
        raise ValueError(f'Effectifs {which} inattendus : {d.topic_id.nunique()} / {len(d)}')
    actual_split = {'train':'TRAIN_UNLABELED','test':'TEST_UNLABELED',
                    'validation':'VALIDATION_HISTORICAL_LABELS'}[which]
    if not d['split'].eq(actual_split).all():
        raise ValueError(f'Colonne split incohérente pour {which}')
    if which != 'validation' and any(c in d for c in ('label','reference_label')):
        raise ValueError(f'Fuite : labels dans les données {which}')
    if which == 'validation' and with_labels:
        if 'reference_label' not in d:
            raise ValueError('reference_label manquant en validation')
        if not d.reference_label.isin(CLASSES).all() or d.groupby('topic_id').reference_label.nunique().gt(1).any():
            raise ValueError('Labels historiques non conformes')
        if d[['topic_id','reference_label']].drop_duplicates().reference_label.value_counts().to_dict() != {'buzz':15,'tendance':15}:
            raise ValueError('Les labels attendus sont 15 buzz et 15 tendances')
    # EN TRAIN/TEST: aucune colonne de label n'est chargée.
    if not with_labels:
        d = d.drop(columns=['reference_label','label'],errors='ignore')
    return d, p


def verify_topic_disjoint():
    # Seule la colonne topic_id est chargée pour contrôler les intersections.
    sets = {}
    for key, name in SPLITS.items():
        d = pd.read_csv(COPIED_ARCHIVE/name, usecols=['topic_id'])
        sets[key] = set(d.topic_id)
    for left,right in (('train','test'),('train','validation'),('test','validation')):
        if sets[left] & sets[right]:
            raise ValueError(f'Fuite entre splits {left}/{right}')
    if len(sets['train']|sets['test']|sets['validation']) != 147:
        raise ValueError('Concepts manquants ou inattendus au niveau du split')


def features_from_frame(frame: pd.DataFrame, cutoff: pd.Timestamp, expected: int | None = None):
    raw = normalize_input(frame)
    features, audit = extract_features(raw, cutoff)
    if expected is not None and len(features) != expected:
        raise ValueError(f'Extraction : {len(features)} concepts, attendu {expected} : ne pas continuer silencieusement')
    return features, audit


def valid_run_id(s: str) -> str:
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,79}',s) or s in {'.','..'}:
        raise ValueError('run-id invalide (lettres, chiffres, tiret, souligné ou point)')
    return s


def status_counts(d: pd.DataFrame):
    return {'n_topics':len(d), 'buzz':int(d.classification.eq('buzz').sum()),
            'tendance':int(d.classification.eq('tendance').sum()),
            'A_REVOIR':int(d.decision_status.eq('A_REVOIR').sum()),
            'median_non_calibrated_score':float(d.score_orientation_non_calibre.median())}


def do_train(args):
    run = RUNS / valid_run_id(args.run_id)
    if run.exists():
        raise FileExistsError(f'Run déjà présent : {run} ; utiliser un nouvel --run-id')
    if not COPIED_ARCHIVE.is_dir():
        raise FileNotFoundError('Commencer par init : archive V3.2 non copiée dans data/')
    verify_topic_disjoint()
    train, path = read_split('train')
    cutoff = pd.Timestamp(args.cutoff) if args.cutoff else pd.to_datetime(train.period_start).max()
    feat, audit = features_from_frame(train, cutoff, expected=94)
    # Le modèle vient d'être instancié : VIDE, pas d'ancien joblib chargé.
    m = M2V4()
    if m.is_fitted:
        raise AssertionError('Le modèle était préentraîné')
    m.fit(feat)
    pred = m.predict(feat)
    run.mkdir(parents=True,exist_ok=False)
    (run/'01_train').mkdir()
    (run/'02_test').mkdir()
    (run/'03_validation').mkdir()
    joblib.dump({
        'model': m, 'version': 'M2_V4_VIERGE_PUIS_ENTRAINE',
        'policy_version': POLICY_VERSION, 'cutoff_trained':cutoff.strftime('%Y-%m'),
        'feature_columns': FEATURE_COLUMNS, 'input_schema': ['topic_id','country_iso2','period_start','value'],
        'source_sha256':sha256(path), 'trained_topic_ids':sorted(train.topic_id.unique()),
    }, run/'01_train'/'modele_entraine.joblib')
    save_csv(run/'01_train'/'features_train.csv', feat)
    save_csv(run/'01_train'/'audit_extraction.csv',audit)
    save_csv(run/'01_train'/'predictions_train_descriptives.csv',pred)
    save_json(run/'01_train'/'rapport_entrainement.json',{
        'version':'M2_V4', 'train_topics':int(len(feat)), 'train_rows':int(len(train)),
        'k_diagnostic':m.k_diagnostic, 'train_distributions_non_eval': status_counts(pred),
        'fit_only_on_train':True, 'training_labels_used':False,
        'validation_not_run':True, 'cutoff':cutoff.strftime('%Y-%m')})
    save_json(run/'01_train'/'provenance.json',{
        'trained_utc':datetime.now(timezone.utc).isoformat(),
        'python':platform.python_version(), 'sklearn':sklearn.__version__,
        'train_sha256':sha256(path), 'code_sha256':sha256(HERE/'src'/'m2_model.py'),
        'cutoff':cutoff.strftime('%Y-%m'),
        'labels_not_seen_by_training':True,
    })
    print(json.dumps({'step':'TRAIN_OK', 'run':str(run), 'train_topics':len(feat),
                      'fitted_k':m.k_diagnostic['chosen_k'],
                      'training_label_access':False},indent=2,ensure_ascii=False))
    return run


def wilson_95(n_ok:int,n:int):
    if n == 0:return [None,None]
    z = 1.959963984540054
    p = n_ok/n
    d = 1+z*z/n
    center = (p+z*z/(2*n))/d
    half = z*math.sqrt((p*(1-p)+z*z/(4*n))/n)/d
    return [float(max(0,center-half)),float(min(1,center+half))]


def metrics_of_labeled(pred:pd.DataFrame) -> tuple[dict,pd.DataFrame,pd.DataFrame]:
    y=pred.reference_label.to_numpy()
    yh=pred.classification.to_numpy()
    mat=confusion_matrix(y,yh,labels=CLASSES)
    prec,rec,f1,sup=precision_recall_fscore_support(y,yh,labels=CLASSES,zero_division=0)
    accuracy=float(accuracy_score(y,yh))
    correct=int((y==yh).sum())
    result={
        'n_topics':int(len(y)), 'accuracy_agreement_with_provisional_reference':accuracy,
        'accuracy_wilson95':wilson_95(correct,len(y)),
        'balanced_accuracy':float(balanced_accuracy_score(y,yh)),
        'f1_macro':float(f1_score(y,yh,labels=CLASSES,average='macro',zero_division=0)),
        'confusion_order':CLASSES,
        'confusion_true_rows_predicted_columns':mat.tolist(),
        'per_class':{label:{'precision':float(prec[i]),'recall':float(rec[i]),
            'f1':float(f1[i]),'support':int(sup[i])} for i,label in enumerate(CLASSES)},
        'flagged_a_revoir':int(pred.decision_status.eq('A_REVOIR').sum()),
        'errors_flagged':int((~pred.reference_label.eq(pred.classification) & pred.decision_status.eq('A_REVOIR')).sum()),
        'errors_unflagged':int((~pred.reference_label.eq(pred.classification) & pred.decision_status.ne('A_REVOIR')).sum()),
        'baselines':{},
        'reference_is_independent_ground_truth':False,
        'note':'Accord avec labels historiques provisoires, non score prospectif indépendant.'
    }
    for fixed in CLASSES:
        yp=np.repeat(fixed,len(y))
        result['baselines'][f'classe_constante_{fixed}']={
            'accuracy':float(accuracy_score(y,yp)),
            'f1_macro':float(f1_score(y,yp,labels=CLASSES,average='macro',zero_division=0))}
    mframe=pd.DataFrame(mat,index=[f'vrai_{x}' for x in CLASSES],columns=[f'predit_{x}' for x in CLASSES]).reset_index(names='reference_label')
    detail=pd.DataFrame(classification_report(y,yh,labels=CLASSES,output_dict=True,zero_division=0)).transpose().reset_index(names='classe')
    return result,mframe,detail


def plot_confusion(mat: pd.DataFrame, path:Path):
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        vals=mat.iloc[:,1:].to_numpy(dtype=int)
        fig,ax=plt.subplots(figsize=(5,4))
        ax.imshow(vals,cmap='Blues')
        ax.set_xticks(range(2),CLASSES)
        ax.set_yticks(range(2),CLASSES)
        ax.set_xlabel('Prédit M2')
        ax.set_ylabel('Référence historique')
        ax.set_title('Matrice de confusion — M2 V4 (labels provisoires)')
        for i in range(2):
            for j in range(2):
                ax.text(j,i,str(vals[i,j]),ha='center',va='center',fontsize=16)
        fig.tight_layout()
        fig.savefig(path,dpi=160)
        plt.close(fig)
        return True
    except ImportError:
        return False


def do_evaluate(args):
    run = RUNS / valid_run_id(args.run_id)
    model_path = run/'01_train'/'modele_entraine.joblib'
    if not model_path.is_file():
        raise FileNotFoundError(f'Entraîner d’abord M2 V4: {model_path}')
    if (run/'02_test'/'predictions_test_sans_labels.csv').exists() or (run/'03_validation'/'metriques_validation_30.json').exists():
        raise FileExistsError('Le run a déjà été évalué : aucun fichier ne sera écrasé. Créer un nouvel --run-id.')
    verify_topic_disjoint()
    # Uniquement les artefacts de confiance produits par cette installation.
    artifact=joblib.load(model_path)
    if artifact['version']!='M2_V4_VIERGE_PUIS_ENTRAINE' or artifact['feature_columns']!=FEATURE_COLUMNS:
        raise ValueError('Artefact M2 V4 incompatible')
    m=artifact['model']
    cutoff=pd.Timestamp(artifact['cutoff_trained']+'-01')
    results={}
    for which in ('test','validation'):
        # Lire SANS labels; l'évaluation commence par la prédiction aveugle.
        frame,path=read_split(which,with_labels=False)
        feat,audit=features_from_frame(frame,cutoff,expected=EXPECTED[which][0])
        if set(feat.topic_id)&set(artifact['trained_topic_ids']):
            raise ValueError('Fuite : concept déjà présent dans les données train')
        out=m.predict(feat)
        results[which]=(out,audit,path)
    test_out,test_a,test_p=results['test']
    valid_out,valid_a,valid_p=results['validation']
    save_csv(run/'02_test'/'predictions_test_sans_labels.csv',test_out)
    save_csv(run/'02_test'/'audit_extraction_test.csv',test_a)
    save_json(run/'02_test'/'diagnostic_test_non_etiquete.json',{
        'n_topics':23, 'classification':status_counts(test_out),
        'accuracy':None, 'f1_macro':None,
        'explanation':'23 concepts sans labels : on ne peut pas calculer de matrice de confusion métier.'})
    # La référence historique n'est lue QU'APRÈS le fit et les prédictions.
    label_rows,_=read_split('validation',with_labels=True)
    labels=label_rows[['topic_id','reference_label']].drop_duplicates()
    joined=valid_out.merge(labels,on='topic_id',how='left',validate='one_to_one')
    if joined.reference_label.isna().any() or len(joined)!=30:
        raise ValueError('Une référence historique manque à un concept prédit')
    joined['accord_reference_historique']=joined.classification.eq(joined.reference_label)
    metrics, matrix, detailed_metrics=metrics_of_labeled(joined)
    save_csv(run/'03_validation'/'predictions_validation_30.csv',joined)
    save_csv(run/'03_validation'/'audit_extraction_validation.csv',valid_a)
    save_csv(run/'03_validation'/'matrice_confusion_30.csv',matrix)
    save_csv(run/'03_validation'/'metriques_par_classe.csv',detailed_metrics)
    save_csv(run/'03_validation'/'desaccords_labels.csv',joined.loc[~joined.accord_reference_historique])
    save_csv(run/'03_validation'/'cas_a_revoir.csv',joined.loc[joined.decision_status.eq('A_REVOIR')])
    save_json(run/'03_validation'/'metriques_validation_30.json',metrics)
    saved_png=plot_confusion(matrix,run/'03_validation'/'matrice_confusion_30.png')
    save_json(run/'rapport_global.json',{
        'version':'M2_V4', 'run_id':args.run_id,
        'train_fitted_only_94':True, 'test_predictions_without_fit':status_counts(test_out),
        'validation_30_historical_provisional':metrics,
        'png_confusion_generated':saved_png,
        'model_sha256':sha256(model_path),
        'input_file_sha256':{'test':sha256(test_p),'validation':sha256(valid_p)},
        'date_utc':datetime.now(timezone.utc).isoformat(),
        'limitations':[
            'Les 30 labels historiques ont pu influencer le développement initial des features/règles.',
            'Ce résultat est un accord historique, pas une mesure indépendante de performance métier.',
            'Les 23 concepts sans labels ne fournissent pas une accuracy de classification.',
            'Les courbes Google Trends normalisées rétrospectivement ne sont pas des snapshots historiques non fuyants.',
            'Le score M2 est une orientation heuristique non calibrée, pas une probabilité.',
            'Validation prospective et nouvelles annotations aveugles encore nécessaires.'
        ]
    })
    print(json.dumps({
        'step':'EVALUATION_OK', 'run':str(run),
        'test_non_etiquete':status_counts(test_out),
        'validation_historique_accuracy':metrics['accuracy_agreement_with_provisional_reference'],
        'validation_historique_f1_macro':metrics['f1_macro'],
        'confusion_true_rows_pred_cols':metrics['confusion_true_rows_predicted_columns'],
        'errors':int((~joined.accord_reference_historique).sum()),
        'independent_test_accuracy':None,
        'note':'30 labels historiquement utilisés pendant le développement : PAS de test final indépendant.'
    },indent=2,ensure_ascii=False))
    return run


def do_predict(args):
    run=RUNS/valid_run_id(args.run_id)
    if args.out.exists():
        raise FileExistsError(f'Destination existe : {args.out}')
    p=run/'01_train'/'modele_entraine.joblib'
    if not p.is_file():
        raise FileNotFoundError(p)
    if not args.input.is_file():
        raise FileNotFoundError(args.input)
    obj=joblib.load(p)
    cutoff=pd.Timestamp(args.cutoff) if args.cutoff else pd.to_datetime(pd.read_csv(args.input,usecols=['period_start']).period_start).max()
    raw=pd.read_csv(args.input,low_memory=False)
    f,a=features_from_frame(raw,cutoff)
    if not len(f):
        raise ValueError('Aucune série admissible (24 mois consécutifs minimum par pays)')
    if set(f.topic_id)!=set(raw.topic_id.astype(str).str.strip()):
        raise ValueError('Certains concepts ne peuvent pas être évalués : vérifier audit/exigence 24 mois')
    pred=obj['model'].predict(f)
    args.out.mkdir(parents=True,exist_ok=False)
    save_csv(args.out/'predictions_m2_v4.csv',pred)
    save_csv(args.out/'audit_extraction.csv',a)
    save_json(args.out/'provenance.json',{
        'model_sha256':sha256(p),'input_sha256':sha256(args.input),
        'n_topics':len(pred),'cutoff':cutoff.strftime('%Y-%m'),
        'trained_through':obj['cutoff_trained'],
        'warning':'Ne pas prétendre backtester avant la date d entraînement avec ce modèle.'})
    print(json.dumps({'step':'PREDICT_OK','topics':len(pred),'out':str(args.out)},indent=2))


def do_evaluate_external(args):
    """Nouveaux labels indépendants (sur le TEST 23), sans réentraînement.

    Ces labels sont des jugements externes ; leur provenance doit être documentée.
    Interdit d'utiliser des prédictions pour annoter puis d'appeler cela indépendant.
    """
    run=RUNS/valid_run_id(args.run_id)
    predictions=run/'02_test'/'predictions_test_sans_labels.csv'
    if not predictions.is_file():
        raise FileNotFoundError('Lancer evaluate avant evaluate-external')
    if args.out.exists():
        raise FileExistsError(f'Destination existe : {args.out}')
    labels=pd.read_csv(args.labels,encoding='utf-8-sig')
    if not {'topic_id','label'}<=set(labels.columns):
        raise ValueError('Fichier de nouvelles annotations requis: topic_id,label')
    if labels.topic_id.duplicated().any() or not labels.label.isin(CLASSES).all():
        raise ValueError('Labels externes dupliqués ou hors buzz/tendance')
    pred=pd.read_csv(predictions,encoding='utf-8-sig')
    if set(pred.topic_id)!=set(labels.topic_id):
        raise ValueError('Nouveaux labels requis pour les 23 topics TEST, ni plus ni moins')
    pred=pred.merge(labels.rename(columns={'label':'reference_label'}),on='topic_id',validate='one_to_one')
    metrics, mat, report=metrics_of_labeled(pred)
    metrics['reference_is_independent_ground_truth'] = None
    metrics['note'] = 'Labels externes déclarés; indépendance et qualité à vérifier par provenance métier.'
    args.out.mkdir(parents=True,exist_ok=False)
    save_csv(args.out/'predictions_avec_labels_nouveaux.csv',pred)
    save_csv(args.out/'matrice_confusion_nouveaux_labels.csv',mat)
    save_csv(args.out/'metriques_par_classe.csv',report)
    save_json(args.out/'metriques_nouveaux_labels.json',metrics)
    save_json(args.out/'provenance.json',{
        'labels_sha256':sha256(args.labels), 'predictions_sha256':sha256(predictions),
        'annotation_protocol':args.annotation_protocol,
        'note':'Documenter annotateurs, date, critères de labeling, et accès ou non aux prédictions.'})
    print(json.dumps({'step':'EVAL_EXTERNAL_OK','n':len(pred),
        'accuracy':metrics['accuracy_agreement_with_provisional_reference'],
        'f1_macro':metrics['f1_macro'], 'out':str(args.out)},indent=2))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('init',help='Copier sans altérer les bases figées V3.2 dans data/')
    a.add_argument('--from-archive',type=Path,default=DEFAULT_ARCHIVE)
    for command in ('train','evaluate','all'):
        p=sub.add_parser(command)
        p.add_argument('--run-id',default='essai_001')
        if command in ('train','all'):
            p.add_argument('--cutoff',default=None,help='Date max par défaut (2026-10); YYYY-MM-DD')
    p=sub.add_parser('predict',help='Prédire sur un nouveau CSV avec les 4 colonnes obligatoires')
    p.add_argument('--run-id',default='essai_001')
    p.add_argument('--input',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--cutoff',default=None)
    p=sub.add_parser('evaluate-external',help='Calculer métriques sur 23 nouveaux labels indépendants')
    p.add_argument('--run-id',default='essai_001')
    p.add_argument('--labels',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--annotation-protocol',default='NON_DOCUMENTE')
    args=parser.parse_args()
    try:
        if args.cmd=='init': init_data(args)
        elif args.cmd=='train': do_train(args)
        elif args.cmd=='evaluate': do_evaluate(args)
        elif args.cmd=='all':
            do_train(args)
            do_evaluate(args)
        elif args.cmd=='predict': do_predict(args)
        elif args.cmd=='evaluate-external': do_evaluate_external(args)
    except (FileExistsError,FileNotFoundError,ValueError,RuntimeError) as e:
        parser.error(str(e))

if __name__=='__main__':
    main()
