"""Validate authentic M1 events; do not generate or infer detector events."""
from __future__ import annotations
import re
from datetime import date
from pathlib import Path
import pandas as pd


def selected_from_events(events:list[dict],as_of:str)->pd.DataFrame:
    """M1 outputs are the upstream detector's real events, never fabricated."""
    if not re.fullmatch(r'\d{4}-\d{2}',as_of):raise ValueError('as_of_month expects YYYY-MM')
    if not events:raise ValueError('No real M1 detection events supplied')
    if len(events)>3000:raise ValueError('Too many M1 events')
    out=[]
    for i,x in enumerate(events):
        if not isinstance(x,dict):raise ValueError(f'Bad M1 record {i}')
        def text(*keys):
            for k in keys:
                if k in x and x[k] is not None:return str(x[k]).strip()
            return ''
        real=text('is_synthetic').lower()
        if real not in ('false','0','no'):raise ValueError('Only real M1 events accepted (is_synthetic=false)')
        emerged=text('is_new_emergence').lower()
        if emerged not in ('true','1','yes'):continue
        source=text('source').lower()
        if not ('google_trends' in source or 'google trends' in source):continue
        topic=text('topic_id','ingredient').lower()
        country=text('country_iso2','country').upper()
        rawdate=text('event_date','date')
        if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{1,99}',topic):raise ValueError('Bad topic id')
        if not re.fullmatch(r'[A-Z]{2}',country):raise ValueError('Bad country code')
        try: d=date.fromisoformat(rawdate)
        except Exception as e:raise ValueError('M1 event_date must be YYYY-MM-DD') from e
        if d.day!=1:raise ValueError('Monthly M1 event date must have day=01')
        if rawdate[:7]>as_of:continue
        out.append({'topic_id':topic,'country_iso2':country,'as_of':rawdate[:7]})
    if not out:raise ValueError('No eligible observed M1 events at as-of date')
    df=pd.DataFrame(out)
    agg=df.groupby('topic_id',sort=True).agg(as_of=('as_of','max'),n_signals_m1=('as_of','size'),
       n_countries_alerted=('country_iso2','nunique')).reset_index()
    return agg


def selected_from_csv(path:Path,as_of:str):
    if not path.is_file():raise FileNotFoundError(f'M1 detection CSV not found: {path}')
    frame=pd.read_csv(path,encoding='utf-8-sig',low_memory=False)
    return selected_from_events(frame.to_dict('records'),as_of)
