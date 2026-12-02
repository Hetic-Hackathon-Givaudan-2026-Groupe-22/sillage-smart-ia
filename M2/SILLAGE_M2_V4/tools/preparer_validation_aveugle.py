#!/usr/bin/env python3
"""SILLAGE M2 V4 — préparer et consolider des annotations aveugles du TEST 23.

Aucun accès aux prédictions M2, aucun changement du modèle, jamais d'écrasement.

Exemples depuis ~/Projects/Givaudan :
  py -3.12 SILLAGE_M2_V4/tools/preparer_validation_aveugle.py prepare
  py -3.12 SILLAGE_M2_V4/tools/preparer_validation_aveugle.py consensus --review-id revue_001
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import re
import tempfile
import pandas as pd
import numpy as np

HERE = Path(__file__).resolve().parents[1]
TEST_PATH = HERE / 'data/GT150_V32_FIGE/02_SPLITS/TEST_23_CONCEPTS_SANS_LABEL.csv'
BUNDLE = HERE / 'validation_independante/lot_test_23_v1'
FIELDS = ['topic_id', 'country_iso2', 'period_start', 'value']
VALID = {'buzz', 'tendance'}
ALLOWED_ANNOTATION = VALID | {'indetermine'}


def digest(path):
    h=hashlib.sha256()
    with open(path,'rb') as fd:
        for block in iter(lambda: fd.read(1<<20),b''):
            h.update(block)
    return h.hexdigest()


def save_json(p, ob):
    with p.open('x',encoding='utf-8') as out:
        json.dump(ob,out,indent=2,ensure_ascii=False,allow_nan=False)


def export_csv(df, path):
    with path.open('x',encoding='utf-8-sig',newline='') as out:
        df.to_csv(out,index=False)


def read_source():
    if not TEST_PATH.is_file():
        raise FileNotFoundError('Base TEST introuvable. Exécuter init dans SILLAGE_M2_V4 au préalable: '+str(TEST_PATH))
    cols = pd.read_csv(TEST_PATH,nrows=0,encoding='utf-8-sig').columns
    if not set(FIELDS).issubset(cols):
        raise ValueError('Colonnes manquantes dans le TEST: '+str(set(FIELDS)-set(cols)))
    # Colonnes explicitement limitées : les éventuels labels/scores ne sont JAMAIS lus.
    raw=pd.read_csv(TEST_PATH,usecols=FIELDS,encoding='utf-8-sig',low_memory=False)
    if len(raw)!=10058 or raw.topic_id.nunique()!=23:
        raise ValueError(f'Effectifs TEST inattendus {len(raw)} lignes / {raw.topic_id.nunique()} concepts')
    if raw[FIELDS].isna().any().any():
        raise ValueError('Valeurs manquantes dans les quatre colonnes TEST')
    if raw.duplicated(['topic_id','country_iso2','period_start']).any():
        raise ValueError('Dates dupliquées pour concept/pays')
    raw['period_start']=pd.to_datetime(raw.period_start,errors='raise')
    raw['value']=pd.to_numeric(raw.value,errors='raise')
    if not raw.value.between(0,100).all():
        raise ValueError('Valeurs hors indice 0-100')
    return raw.sort_values(['topic_id','country_iso2','period_start']).reset_index(drop=True)


def prepare(args):
    if BUNDLE.exists():
        raise FileExistsError(f'Lot déjà créé : {BUNDLE} (aucun écrasement)')
    raw=read_source()
    topics=sorted(raw.topic_id.astype(str).unique().tolist())
    BUNDLE.parent.mkdir(parents=True,exist_ok=True)
    # Préparation dans un dossier temporaire; publication atomique en fin de préparation.
    with tempfile.TemporaryDirectory(prefix='.lot_test_23_prepare_',dir=BUNDLE.parent) as td:
        work=Path(td)
        rows=[]
        for t,g in raw.groupby('topic_id'):
            rows.append({'topic_id':t,'pays_disponibles':', '.join(sorted(g.country_iso2.unique())),
                         'n_pays':int(g.country_iso2.nunique()),
                         'debut':g.period_start.min().strftime('%Y-%m'),
                         'fin':g.period_start.max().strftime('%Y-%m'),
                         'observations':int(len(g))})
        export_csv(pd.DataFrame(rows).sort_values('topic_id'),work/'index_concepts_sans_predictions.csv')
        raw_export=raw.copy();raw_export['period_start']=raw_export.period_start.dt.strftime('%Y-%m-%d')
        export_csv(raw_export,work/'series_test_sans_predictions.csv')
        for name in ('A','B'):
            frame=pd.DataFrame({'topic_id':topics,'label':['']*len(topics),
                 'confiance_1_5':['']*len(topics),'justification':['']*len(topics),
                 'source_externe_url':['']*len(topics),'date_source':['']*len(topics)})
            export_csv(frame,work/f'annotations_annotateur_{name}.csv')
        export_csv(pd.DataFrame({'topic_id':topics,'label_arbitre':['']*len(topics),
                                 'motif_arbitrage':['']*len(topics),'source_externe_url':['']*len(topics)}),
                   work/'arbitrage_si_desaccord.csv')
        figures_generated=False
        try:
            import matplotlib
            matplotlib.use('Agg')
            import matplotlib.pyplot as plt
            (work/'courbes').mkdir()
            for topic,grp in raw.groupby('topic_id'):
                fig, ax=plt.subplots(figsize=(9,3.5))
                for market,g in grp.groupby('country_iso2'):
                    ax.plot(g.period_start,g.value,label=str(market),lw=1.35)
                ax.set_title(str(topic))
                ax.set_ylabel('Indice relatif Google Trends 0–100')
                ax.set_xlabel('Mois')
                ax.legend(loc='upper left',ncol=min(5,grp.country_iso2.nunique()),fontsize=8)
                ax.set_ylim(0,105)
                fig.autofmt_xdate()
                fig.tight_layout()
                safe=re.sub(r'[^a-zA-Z0-9_.-]+','_',str(topic))[:80]
                fig.savefig(work/'courbes'/f'{safe}.png',dpi=120)
                plt.close(fig)
            figures_generated=True
        except ImportError:
            pass
        protocole={
            'lot':'TEST_23_V4','source_SHA256':digest(TEST_PATH),'n_topics':23,
            'n_rows':10058,'labels_generes_automatiquement':False,
            'predictions_M2_utilisees':False,'figures_generees':figures_generated,
            'statut':'EN_ATTENTE_ANNOTATIONS_HUMAINES',
            'date_creation_utc':datetime.now(timezone.utc).isoformat(),
            'instructions':[
                'Annotateurs A et B : annoter sans regarder les fichiers runs/ ni les décisions du modèle.',
                'Fournir label=buzz, tendance ou indetermine. Ne pas forcer les cas incertains.',
                'Documenter la justification et des preuves externes datées, indépendantes du modèle.',
                'Buzz : intérêt fortement concentré autour de pics, suivi d’un déclin durable.',
                'Tendance : intérêt durable et/ou une progression maintenue sur une période significative.',
                'Considérer pics multiples, saisonnalité, couverture partielle, marché local et changements de requêtes.',
                'Se placer à la date de décision octobre 2026 pour cette évaluation rétrospective, sans prétendre valider l’anticipation future.',
                'En cas de désaccord, un arbitre indépendant peut remplir arbitrage_si_desaccord.csv sans consulter M2.',
                'Ne communiquer les labels à l’outil d’évaluation qu’une fois la campagne d’annotation terminée.'
            ],
        }
        save_json(work/'protocole_annotation.json',protocole)
        (work/'LIRE_AVANT_ANNOTATION.txt').write_text(
            'SILLAGE M2 V4 — ANNOTATION AVEUGLE\n\n'
            'Objectif : créer des références indépendantes pour les 23 concepts TEST.\n'
            'A et B remplissent séparément leurs fichiers, sans voir les prédictions M2 ni les labels historiques.\n'
            'Labels : buzz / tendance / indetermine. Ne jamais inventer un label par obligation.\n'
            'Chaque décision doit être justifiée, idéalement avec des sources métier externes datées.\n'
            'Les courbes présentent uniquement les indices temporels observés ; aucune classe M2.\n'
            'Google Trends mesure des indices relatifs, pas des volumes comparables entre requêtes/pays.\n'
            'Après annotation : consensus puis evaluate-external ; ne pas régler le modèle après avoir vu le TEST.\n',
            encoding='utf-8')
        # os.rename refuse sur Windows si destination existe; re-vérifier avant publication.
        if BUNDLE.exists():
            raise FileExistsError(f'Destination créée entre temps : {BUNDLE}')
        os.rename(work,BUNDLE)
    print(json.dumps({'step':'BLIND_PACK_READY','location':str(BUNDLE),'n_topics':23,
                      'n_rows':10058,'charts_available':figures_generated,
                      'labels_revealed':False,'model_predictions_accessed':False},indent=2,ensure_ascii=False))


def read_annotation(path,topics,column):
    if not path.is_file():
        raise FileNotFoundError(path)
    d=pd.read_csv(path,dtype=str,encoding='utf-8-sig',keep_default_na=False)
    if not {'topic_id',column}.issubset(d.columns):
        raise ValueError(f'Colonnes manquantes dans {path.name}: topic_id,{column}')
    if d.topic_id.duplicated().any() or set(d.topic_id)!=set(topics):
        raise ValueError(f'{path.name} doit avoir exactement 23 topics distincts')
    d=d[['topic_id',column]].copy();d[column]=d[column].str.strip().str.lower()
    if not set(d[column].unique()).issubset(ALLOWED_ANNOTATION|{''}):
        raise ValueError(f'Label invalide dans {path.name}, autorisés buzz/tendance/indetermine')
    return d


def consensus(args):
    if not BUNDLE.is_dir():
        raise FileNotFoundError('Exécuter prepare avant consensus')
    if not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,70}',args.review_id):
        raise ValueError('review-id invalide')
    result=BUNDLE/'revues'/args.review_id
    if result.exists():
        raise FileExistsError(f'Revue déjà existante : {result}')
    meta=pd.read_csv(BUNDLE/'index_concepts_sans_predictions.csv',dtype=str,encoding='utf-8-sig')
    topics=meta.topic_id.tolist()
    a=read_annotation(BUNDLE/'annotations_annotateur_A.csv',topics,'label').rename(columns={'label':'A'})
    b=read_annotation(BUNDLE/'annotations_annotateur_B.csv',topics,'label').rename(columns={'label':'B'})
    arb=read_annotation(BUNDLE/'arbitrage_si_desaccord.csv',topics,'label_arbitre').rename(columns={'label_arbitre':'arbitre'})
    joined=a.merge(b,on='topic_id',validate='one_to_one').merge(arb,on='topic_id',validate='one_to_one')
    joined=joined.sort_values('topic_id').reset_index(drop=True)
    both=joined.A.isin(VALID) & joined.B.isin(VALID)
    both_agree=both & (joined.A==joined.B)
    not_agreed=~both_agree
    def decide(row):
        if row.A in VALID and row.B in VALID and row.A==row.B:
            return row.A
        if row.arbitre in VALID: return row.arbitre
        return ''
    joined['label_final']=joined.apply(decide,axis=1)
    complete=int((joined.label_final!='').sum())==23
    # Kappa sur les paires renseignées, pas seulement celles qui sont d'accord.
    kappa=None
    if both.sum()>=2:
        from sklearn.metrics import cohen_kappa_score
        k=float(cohen_kappa_score(joined.loc[both,'A'],joined.loc[both,'B'],labels=['buzz','tendance']))
        if np.isfinite(k):kappa=k
    result.mkdir(parents=True,exist_ok=False)
    export_csv(joined,result/'accord_et_resolution.csv')
    export_csv(joined.loc[not_agreed],result/'desaccords_et_non_renseignes.csv')
    final=None
    if complete:
        final=result/'labels_test_23_pour_evaluation.csv'
        export_csv(joined[['topic_id','label_final']].rename(columns={'label_final':'label'}),final)
    manifest={'status':'LABELS_READY_FOR_FINAL_EVALUATION' if complete else 'NOT_READY',
              'n_topics':23,'n_labels_resolus':int((joined.label_final!='').sum()),
              'n_paires_pour_kappa':int(both.sum()),'n_accords_bruts':int(both_agree.sum()),
              'n_a_arbitrer_ou_indetermines':int(not_agreed.sum()),
              'cohen_kappa_two_annotators':kappa,
              'labels_for_evaluation':str(final) if final else None,
              'source_annotation_SHA256':{p.name:digest(p) for p in [BUNDLE/'annotations_annotateur_A.csv',BUNDLE/'annotations_annotateur_B.csv',BUNDLE/'arbitrage_si_desaccord.csv']},
              'note':'Les labels sont déclarés indépendants uniquement si le protocole d’annotation a été respecté.'}
    save_json(result/'rapport_accord_annotations.json',manifest)
    print(json.dumps(manifest,indent=2,ensure_ascii=False))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='command',required=True)
    sub.add_parser('prepare',help='Créer courbes et formulaires aveugles, sans lire M2')
    c=sub.add_parser('consensus',help='Consolider A/B et arbitrage, sans lire M2')
    c.add_argument('--review-id',default='revue_001')
    args=parser.parse_args()
    if args.command=='prepare':prepare(args)
    else:consensus(args)
if __name__=='__main__': main()
