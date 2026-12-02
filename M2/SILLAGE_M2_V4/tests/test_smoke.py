"""Test intégral sur données 100% synthétiques, jamais livré comme performance réelle.
Exécution: py -3.12 SILLAGE_M2_V4/tests/test_smoke.py
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import shutil
import subprocess
import sys
import hashlib

import numpy as np
import pandas as pd

PROJECT = Path(__file__).resolve().parents[1]


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(*command, env=None):
    p=subprocess.run([sys.executable,*map(str,command)],text=True,capture_output=True,env=env)
    if p.returncode:
        raise AssertionError(f'Commande échouée: {command}\nSTDOUT:\n{p.stdout}\nSTDERR:\n{p.stderr}')
    print(p.stdout[:1200])
    return p


def main():
    with TemporaryDirectory(prefix='sillage_m2_v4_smoke_') as temp:
        root=Path(temp)
        target=root/'SILLAGE_M2_V4'
        shutil.copytree(PROJECT,target,ignore=shutil.ignore_patterns('__pycache__','*.pyc','GT150_V32_FIGE','essai_001'))
        source=root/'frozen_reference'
        (source/'01_BASE_MAITRE').mkdir(parents=True)
        (source/'02_SPLITS').mkdir()
        (source/'03_AUDIT').mkdir()
        rng=np.random.default_rng(42)
        dates=pd.date_range('2019-01-01', periods=94, freq='MS').strftime('%Y-%m-%d')
        countries=['AE','FR','US','JP','KR']
        specs=[('train',94,405),('test',23,107),('validation',30,124)]
        filenames={
            'train':'TRAIN_94_CONCEPTS_SANS_LABEL.csv',
            'test':'TEST_23_CONCEPTS_SANS_LABEL.csv',
            'validation':'VALIDATION_30_CONCEPTS_LABELS_HISTORIQUES.csv'}
        count=0
        for split,n_topics,n_series in specs:
            base=n_series//n_topics
            extras=n_series%n_topics
            label={'train':'TRAIN_UNLABELED','test':'TEST_UNLABELED',
                   'validation':'VALIDATION_HISTORICAL_LABELS'}[split]
            rows=[]
            for i in range(n_topics):
                topic=f'synthetic_{count:03d}'
                count+=1
                n=base+int(i<extras)
                kind='buzz' if i%2==0 else 'tendance'
                for country in countries[:n]:
                    t=np.arange(94)
                    if kind=='buzz':
                        signal=8+77*np.exp(-((t-40)/8)**2)
                    else:
                        signal=4+64/(1+np.exp(-(t-39)/13))
                    signal=np.clip(signal+rng.normal(0,3,94),0,100)
                    for date,value in zip(dates,signal):
                        row={'topic_id':topic,'country_iso2':country,'period_start':date,
                             'value':round(float(value),5),'normalization_scope_id':topic+'_'+country,
                             'data_status':'SYNTHETIC_SMOKE_TEST_ONLY',
                             'split':label}
                        if split=='validation':row['reference_label']=kind
                        rows.append(row)
            df=pd.DataFrame(rows)
            assert len(df)==n_series*94,(split,len(df))
            df.to_csv(source/'02_SPLITS'/filenames[split],index=False,encoding='utf-8-sig')
        files={str(p.relative_to(source)):digest(p) for p in source.rglob('*') if p.is_file()}
        (source/'03_AUDIT'/'MANIFEST_SHA256.json').write_text(json.dumps({'files_sha256':files}),encoding='utf-8')
        env={**os.environ,'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1'}
        script=target/'run_m2_v4.py'
        run(script,'init','--from-archive',source,env=env)
        assert (target/'data'/'GT150_V32_FIGE'/'02_SPLITS'/filenames['train']).is_file()
        run(script,'all','--run-id','essai_001',env=env)
        report=json.loads((target/'runs'/'essai_001'/'rapport_global.json').read_text(encoding='utf-8'))
        assert report['train_fitted_only_94']
        assert len(pd.read_csv(target/'runs'/'essai_001'/'02_test'/'predictions_test_sans_labels.csv'))==23
        assert len(pd.read_csv(target/'runs'/'essai_001'/'03_validation'/'predictions_validation_30.csv'))==30
        assert int(np.asarray(report['validation_30_historical_provisional']['confusion_true_rows_predicted_columns']).sum())==30
        assert (target/'runs'/'essai_001'/'01_train'/'modele_entraine.joblib').is_file()
        new=source/'02_SPLITS'/filenames['test']
        run(script,'predict','--run-id','essai_001','--input',new,'--out',root/'pred_new',env=env)
        labels=pd.DataFrame({'topic_id':sorted(pd.read_csv(new).topic_id.unique()),'label':['buzz']*23})
        labels.to_csv(root/'new_labels.csv',index=False)
        run(script,'evaluate-external','--run-id','essai_001','--labels',root/'new_labels.csv',
            '--out',root/'external','--annotation-protocol','smoke test only',env=env)
        # Absence d'écrasement : un deuxième all DOIT échouer sans altérer les artefacts.
        proc=subprocess.run([sys.executable,str(script),'all','--run-id','essai_001'],
            capture_output=True,text=True,env=env)
        assert proc.returncode!=0, 'Écrasement inattendu'
        print('SMOKE_TEST_OK 147 concepts / 59784 lignes / entraînement + test + validation + prédiction')

if __name__=='__main__':main()
