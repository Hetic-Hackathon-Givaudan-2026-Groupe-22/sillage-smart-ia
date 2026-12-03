"""Frozen inference only, using the existing SILLAGE V4.3 / V1 / V2 / V3 code.
The model artifacts are checked BEFORE deserializing joblib and torch weights.
"""
from __future__ import annotations
import hashlib,json,sys
from pathlib import Path
from functools import lru_cache
import numpy as np
import pandas as pd
from .settings import Settings,ROOT,GT_SHA,M2_SHA,V1_SHA,V3_SHA
from pipeline_daily import releases


def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1<<20),b''):h.update(b)
    return h.hexdigest()


def must_sha(path, expected, what):
    if not path.is_file():raise FileNotFoundError(f'{what}: missing {path}')
    got=digest(path)
    if got!=expected:raise ValueError(f'{what}: SHA-256 mismatch; expected {expected}, got {got}')
    return got


def runtime_status(cfg:Settings):
    paths=cfg.paths()
    present={k:p.is_file() for k,p in paths.items()}
    runtime=all(present[k] for k in present if k!='m1_events')
    return {'ready_for_dynamic_inference':runtime,
        'artifacts_present':present, 'missing':[k for k,v in present.items() if not v],
        'as_of_supported':releases.available(),
        'as_of_policy':'2026-10 = GT150 gelé ; mois suivants = releases automatiques contrôlées (pipeline_daily/releases.py)',
        'mode':'real_frozen_models' if runtime else 'demo_only_precomputed_real_cases',
        'integrity_status':'FILE_EXISTENCE_ONLY; run preflight.py --strict for SHA-256 verification'}

class FrozenRuntime:
    def __init__(self,cfg:Settings,as_of:str='2026-10'):
        import torch,joblib
        self.cfg=cfg
        data=releases.resolve(as_of)   # ValueError si aucune release validée pour ce mois
        self.as_of=as_of
        self.gt_path=cfg.gt if data['kind']=='FROZEN_GT150' else data['path']
        for key,p in cfg.paths().items():
            if key=='m1_events':continue # validated on call, not a model artifact
            if not p.is_file():raise FileNotFoundError(f'{key}: {p}')
        self.gt_sha=must_sha(cfg.gt,GT_SHA,'GT150 real source') if data['kind']=='FROZEN_GT150' else \
            must_sha(self.gt_path,data['sha256'],f'GT auto release {as_of}')
        must_sha(cfg.m2_model,M2_SHA,'M2 V4.3 frozen model')
        must_sha(cfg.v1,V1_SHA,'M3 CNN V1 frozen weights')
        must_sha(cfg.v3,V3_SHA,'M3 V3 frozen model')
        sys.path.insert(0,str(ROOT/'M2/SILLAGE_M2_V4/v43'))
        sys.path.insert(0,str(ROOT/'M3'))
        sys.path.insert(0,str(ROOT/'M3/persistance_v2/src'))
        sys.path.insert(0,str(ROOT/'M3/persistance_v2/src'))
        sys.path.insert(0,str(ROOT/'M3/optimisation_v3/src'))
        import run_v43 as v43
        import predict_agent as v2agent
        import optimiser_v3 as v3opt
        import enrichir_agent_v3 as v3adapter
        from M3.pretest_v31.src.consolider_agent import consolidate
        self.v43,self.v2agent,self.v3opt,self.v3adapter,self.consolidate=v43,v2agent,v3opt,v3adapter,consolidate
        self.torch=torch
        self.m2=joblib.load(cfg.m2_model)  # verified trusted file
        if self.m2.get('model_version')!=v43.MODEL_VERSION:raise ValueError('M2 version mismatch')
        self.v2model,self.lr,self.v1,self.v2manifest=v2agent.load_trusted_models(
            cfg.v2,cfg.v2_logistic,cfg.v2_manifest,cfg.v1)
        self.v3artifact=v3adapter.check_model(cfg.v3,cfg.v3_report)
        self.gt=pd.read_csv(self.gt_path,encoding='utf-8-sig',low_memory=False)
        required={'topic_id','country_iso2','period_start','value','is_synthetic','data_status','normalization_scope_id','source_url'}
        if not required<=set(self.gt.columns):raise ValueError(f'GT150 columns missing {required-set(self.gt.columns)}')
        if not self.gt.is_synthetic.astype(str).str.lower().eq('false').all():raise ValueError('Synthetic GT source rejected')
        if not self.gt.data_status.eq('TECHNICAL_PASS_NOT_BUSINESS_VALIDATED').all():raise ValueError('Unverified GT source release')
        self.gt['month']=pd.to_datetime(self.gt.period_start,errors='raise').dt.strftime('%Y-%m')
        if self.gt.duplicated(['topic_id','country_iso2','month']).any():raise ValueError('Duplicate GT series rows')
        if not self.gt.value.between(0,100).all():raise ValueError('Invalid GT indices')

    def run(self,selected:pd.DataFrame,as_of:str):
        # Frozen models, data release checked for this as_of only; no prior-date backtest claimed.
        if as_of!=self.as_of:raise ValueError(f'Runtime loaded for as_of_month={self.as_of}, not {as_of}')
        if selected.empty:raise ValueError('No observed M1 topics')
        topics=set(selected.topic_id)
        gt=self.gt.loc[self.gt.topic_id.isin(topics)&self.gt.month.le(as_of)].copy()
        if gt.empty:raise ValueError('M1 concepts absent from GT150; no fabricated predictions')
        present=set(gt.topic_id)
        excluded=[{'topic_id':t,'reason':'NOT_IN_GT150'} for t in sorted(topics-present)]
        # M2's original v43 predictor expects canonical input from the normalized GT150.
        gt_m2=gt.copy()
        gt_m2['date']=pd.to_datetime(gt_m2.period_start)
        m2out,_=self.v43.predict_topics(self.m2['classifier'],self.m2['ambiguity_detector'],
              self.m2['ambiguity_threshold'],gt_m2)
        if m2out.topic_id.duplicated().any():raise ValueError('M2 duplicate topic results')
        m2dict=m2out.set_index('topic_id').to_dict('index')
        m1dict=selected.set_index('topic_id').to_dict('index')
        v2=self.v2agent.v2
        payloads=[];decisions=[]
        for (topic,country),group in gt.groupby(['topic_id','country_iso2'],sort=True):
            source,reason=self.v3adapter.analyze_real(gt,topic,country,as_of)
            if reason!='OK':
                excluded.append({'topic_id':topic,'country_iso2':country,'reason':reason})
                continue
            X=(source.value.to_numpy(dtype=np.float32)[None,None,:]/100.0)
            futures,score_cnn=v2.infer(self.v2model,X)
            score_lr=v2.infer_linear_json(X,self.lr)
            inp=self.torch.from_numpy(X).float()
            with self.torch.inference_mode():
                h=self.torch.tensor([1,3,6])
                predictions=(self.v1(inp.repeat(3,1,1),h).clamp(0,1)*100).numpy()
            m2row=m2dict.get(topic)
            if m2row is None:raise ValueError(f'M2 missing status for {topic}')
            m2row={'topic_id':topic,**m2row}
            if str(m2row['as_of_month'])!=as_of:raise ValueError(f'M2 time mismatch for {topic}')
            m1row=dict(m1dict[topic])
            m1row['as_of']=str(m1row['as_of'])
            row=self.v2agent.to_row_json(topic,country,source.iloc[-1],source,X[0],as_of,
                m1row,m2row,futures[0],float(score_cnn[0]),float(score_lr[0]),predictions)
            if self.gt_sha!=GT_SHA:  # release automatique : tracer la donnée réellement utilisée
                row['evidence'][0].update(dataset=f'GT_AUTO_RELEASE_{as_of}',source_gt_sha256=self.gt_sha)
            if pd.isna(m2row.get('classification')):
                row['m2_context']['classification_global']=None
            ft=self.v3opt.asof_features(X,pd.DataFrame({'topic_id':[topic],
                  'country_iso2':[country],'as_of_month':[as_of]}))
            score=float(self.v3artifact['model'].predict_proba(ft[self.v3artifact['features']])[:,1][0])
            quality=bool(v2.quality_gate(X)[0])
            raw=str(self.v3opt.gate([score],[quality],self.v3artifact['threshold'])[0])
            v3gate,wording=self.v3adapter.business_gate(raw,row)
            row['m3_persistence_v3']={
                'schema_version':'sillage_m3_v3_persistence_supplement_v1',
                'decision_6m_raw_statistical_model':raw,
                'decision_agent_secure':v3gate,'score_not_calibrated':round(score,6),
                'quality_gate_24_months':quality,'observation_latest_month':as_of,
                'model_sha256':V3_SHA,'source_gt_sha256':self.gt_sha,
                'evidence_normalization_scope':str(source.normalization_scope_id.iloc[-1]),
                'evidence_source_url':str(source.source_url.iloc[-1]),
                'rag_sentence_fr':wording,'horizon_months':6,
                'duration_exact_months_known':False,'confidence_calibrated':False,
                'requires_independent_validation':True,'cannot_claim':['sales','commercial_success',
                  'causal_propagation','trend_duration_beyond_6_months']}
            case=self.consolidate(row)
            case['model_history']['m1']['last_detection_date']=m1row['as_of']
            payloads.append(row);decisions.append(case)
        if not decisions:raise ValueError('No 24 consecutive months for any real M1/GT150 series')
        return {'decisions':decisions,'raw_payloads':payloads,'excluded_series':excluded,
                'm2_by_topic':json.loads(m2out.to_json(orient='records',force_ascii=False)),'as_of_month':as_of,
                'model_sha256':{'m2':M2_SHA,'v1':V1_SHA,'v3':V3_SHA,'gt150':GT_SHA},
                'data_release':{'as_of_month':self.as_of,'sha256':self.gt_sha,'path':self.gt_path.name},
                'no_refit':True,'target_metric':'relative_search_interest_index_not_sales',
                'test23_used_for_training':False,'human_decision_required':True}

@lru_cache(maxsize=2)
def get_frozen_runtime(as_of:str='2026-10'):
    return FrozenRuntime(Settings.from_env(),as_of)
