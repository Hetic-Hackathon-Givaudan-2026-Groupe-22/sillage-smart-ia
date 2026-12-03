"""Agent 2 — calcul M4 inter-marchés sur GT150, strictement « as-of ». Aucun entraînement.

Deux méthodes, toutes deux limitées aux mois <= as_of_month :
  1. premier signal de hausse confirmé par pays (algorithme M4 v0.1 de l'équipe, seuils 6/8/12 points) ;
  2. corrélation décalée des variations mensuelles avec le marché candidat meneur (indicatif).
Les indices Google Trends sont normalisés par pays : on compare des DATES, jamais des niveaux.
"""
from __future__ import annotations
from functools import lru_cache
import hashlib
from pathlib import Path
import re
import tempfile

import numpy as np
import pandas as pd

from . import m4_core as core
from .settings import AS_OF_MAX, GT_SHA, Settings
from pipeline_daily import releases

SCHEMA_VERSION = 'sillage_agent2_m4_v1'
MARKETS = ('FR', 'US', 'JP', 'KR', 'AE')
PAYS = {'FR': 'France', 'US': 'États-Unis', 'JP': 'Japon', 'KR': 'Corée du Sud', 'AE': 'Émirats arabes unis'}
MIN_MONTHS = 24          # longueur minimale exigée par M4 v0.1
CORR_MIN_MONTHS = 36     # corrélation décalée seulement sur séries assez longues
CORR_MAX_LAG = 12
CORR_MIN = 0.30          # en dessous : lag laissé à null


def _sha(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if sha == GT_SHA:
        return sha, 'exact'
    crlf = hashlib.sha256(raw.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')).hexdigest()
    return sha, ('identique_apres_fin_de_ligne_CRLF' if crlf == GT_SHA else 'DIFFERENT')


@lru_cache(maxsize=2)
def dataset(as_of_month: str = AS_OF_MAX) -> dict:
    """GT150 gelé jusqu'à 2026-10 ; au-delà, uniquement une release automatique validée."""
    cfg = Settings.from_env()
    path = cfg.gt
    if as_of_month > AS_OF_MAX:
        rel = releases.resolve(as_of_month)          # ValueError si non validée
        path = rel['path']
    if not path.is_file():
        raise FileNotFoundError(f'GT150 introuvable : {path}')
    if path == cfg.gt:
        sha, status = _sha(cfg.gt)
    else:
        sha, status = rel['sha256'], 'release_auto_sha256_verifiee'
    df = pd.read_csv(path, dtype={'topic_id': 'string', 'country_iso2': 'string'})
    if 'frequency' not in df.columns:
        df['frequency'] = 'monthly'
    df['month'] = df['period_start'].astype(str).str[:7]
    return {'df': df, 'sha256': sha, 'sha_status': status, 'path': str(path),
            'topics': sorted(df.topic_id.unique()), 'max_month': df['month'].max()}


def cfg_gt():
    return Settings.from_env().gt


def _series(topic_df: pd.DataFrame) -> list[dict]:
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp)/'topic.csv'
        topic_df.drop(columns=['month']).to_csv(p, index=False)
        return core.load_series(p)


def _midx(m: str) -> int:
    y, mo = m.split('-')
    return int(y)*12 + int(mo)


def _lagged_corr(lead: pd.Series, other: pd.Series) -> dict | None:
    """Lag (mois) maximisant la corrélation des variations mensuelles ; positif = `other` après `lead`."""
    both = pd.concat([lead, other], axis=1, join='inner').dropna()
    if len(both) < CORR_MIN_MONTHS:
        return None
    a, b = both.iloc[:, 0].diff().dropna().to_numpy(), both.iloc[:, 1].diff().dropna().to_numpy()
    best = None
    for lag in range(-CORR_MAX_LAG, CORR_MAX_LAG + 1):
        x, y = (a[:len(a)-lag], b[lag:]) if lag >= 0 else (a[-lag:], b[:len(b)+lag])
        if len(x) < CORR_MIN_MONTHS - 1 or x.std() == 0 or y.std() == 0:
            continue
        r = float(np.corrcoef(x, y)[0, 1])
        if best is None or r > best[1]:
            best = (lag, r, len(x))
    if best is None or best[1] < CORR_MIN:
        return {'lag_months': None, 'correlation': None if best is None else round(best[1], 3),
                'n_variations': None if best is None else best[2], 'reason': 'corrélation trop faible'}
    return {'lag_months': best[0], 'correlation': round(best[1], 3), 'n_variations': best[2], 'reason': None}


def analyze(topic_id: str, as_of_month: str = AS_OF_MAX) -> dict:
    if not re.fullmatch(r'\d{4}-(0[1-9]|1[0-2])', as_of_month):
        raise ValueError('as_of_month doit être au format YYYY-MM')
    ds = dataset(as_of_month if as_of_month > AS_OF_MAX else AS_OF_MAX)
    if as_of_month > ds['max_month']:
        raise ValueError(f"as_of_month postérieur aux données GT150 ({ds['max_month']})")
    if topic_id not in ds['topics']:
        raise KeyError(topic_id)
    tdf = ds['df'][(ds['df'].topic_id == topic_id) & (ds['df'].month <= as_of_month)]
    limitations = ['Chronologie de signaux de recherche Google Trends : aucune causalité, aucun volume, aucune vente.',
                   'Indices 0-100 normalisés séparément par pays : seules les dates sont comparées.',
                   f"La normalisation Google Trends de l'export couvre jusqu'à {ds['max_month']} : rétrospectif, pas strictement prospectif."]
    markets, excluded = [], []
    for c in MARKETS:
        n = int((tdf.country_iso2 == c).sum())
        if n >= MIN_MONTHS:
            markets.append(c)
        else:
            excluded.append({'market': c, 'reason': 'série absente' if n == 0 else f'série trop courte ({n} mois < {MIN_MONTHS})'})
    tdf = tdf[tdf.country_iso2.isin(markets)]
    base = {'schema_version': SCHEMA_VERSION, 'topic_id': topic_id, 'as_of_month': as_of_month,
            'markets_analyzed': markets, 'markets_excluded': excluded,
            'causality_claimed': False, 'human_decision_required': True,
            'data_provenance': {'dataset': ('GT150 TECH_PASS (02_M3_M4_SERIES_94MOIS_TECH_PASS.csv)'
                                            if ds['path'] == str(cfg_gt()) else f"Release automatique {ds['max_month']} ({Path(ds['path']).name})"),
                                'sha256': ds['sha256'], 'sha256_check': ds['sha_status'],
                                'last_month_used': tdf.month.max() if len(tdf) else None,
                                'rows_after_as_of_used': int((tdf.month > as_of_month).sum())},
            'method': {'first_signal': 'M4 v0.1 : un mois T est confirmé si >= 2 des 3 derniers mois dépassent la médiane '
                                       'des 12 mois précédents + seuil max(8 pts, 35 %, 2×MAD) ; sensibilité 6/8/12 pts',
                       'lagged_correlation': f'variations mensuelles, lags -{CORR_MAX_LAG}..+{CORR_MAX_LAG}, '
                                             f'>= {CORR_MIN_MONTHS} mois, r >= {CORR_MIN}, indicatif'}}
    if len(markets) < 2:
        return {**base, 'lead_market_candidate': None, 'first_signals': [], 'lags': [], 'evidence': [],
                'limitations': limitations + ['Moins de deux marchés exploitables : aucune comparaison possible.']}
    series = _series(tdf)
    tl = core.timelines(series)
    _, summ = core.cross_market(tl)
    s = summ.iloc[0]
    sens = core.sensitivity(series, summ).iloc[0]
    first = s.first_observed_signal_month if isinstance(s.first_observed_signal_month, str) else None
    leaders = [x for x in str(s.first_markets_tied or '').split(';') if x and x != 'nan']
    evidence, first_signals = [], []
    for _, r in tl.sort_values(['first_signal_month', 'country'], na_position='last').iterrows():
        fs = r.first_signal_month or None
        eid = f'E{len(evidence)+1}'
        first_signals.append({'market': r.country, 'first_signal_month': fs, 'evidence_id': eid,
                              'early_boundary_flag': bool(r.early_boundary_flag)})
        if fs and first and r.country not in leaders:
            gap = f", soit {_midx(fs) - _midx(first)} mois calendaires après le premier signal observé ({first})"
        elif fs and r.country in leaders:
            gap = ' (premier signal observé)'
        else:
            gap = ''
        evidence.append({'id': eid, 'market': r.country, 'type': 'first_confirmed_rise', 'month': fs,
                         'text': (f"{PAYS[r.country]} ({r.country}) : premier signal de hausse confirmé {fs}{gap}." if fs
                                  else f"{PAYS[r.country]} ({r.country}) : aucun signal de hausse confirmé jusqu'à {as_of_month}."),
                         'source_url': r.source_url, 'query': r.query_original})
    lead = leaders[0] if len(leaders) == 1 else None
    lags = []
    for fsg in first_signals:
        if not first or fsg['market'] in leaders:
            continue
        lag = (_midx(fsg['first_signal_month']) - _midx(first)) if fsg['first_signal_month'] else None
        lags.append({'from_market': ';'.join(leaders), 'to_market': fsg['market'], 'method': 'first_signal',
                     'lag_months': lag, 'unit': 'mois calendaires',
                     'evidence_ids': [e['id'] for e in evidence if e['market'] in leaders + [fsg['market']]],
                     'note': None if lag is not None else 'pas de signal confirmé : lag laissé à null'})
    if lead:
        piv = tdf.pivot_table(index='month', columns='country_iso2', values='value')
        for c in markets:
            if c == lead:
                continue
            lc = _lagged_corr(piv[lead], piv[c])
            eid = f'E{len(evidence)+1}'
            if lc is None:
                lc = {'lag_months': None, 'correlation': None, 'n_variations': None, 'reason': 'série trop courte'}
            txt = (f"Corrélation décalée des variations (méthode distincte du premier signal) {PAYS[lead]} ({lead}) → "
                   f"{PAYS[c]} ({c}) : lag {lc['lag_months']} mois, "
                   f"r = {lc['correlation']} sur {lc['n_variations']} variations." if lc['lag_months'] is not None
                   else f"Corrélation décalée {lead} → {c} : non retenue ({lc['reason']}).")
            evidence.append({'id': eid, 'market': c, 'type': 'lagged_correlation', 'month': None, 'text': txt,
                             'source_url': None, 'query': None})
            lags.append({'from_market': lead, 'to_market': c, 'method': 'lagged_correlation',
                         'lag_months': lc['lag_months'], 'unit': 'mois', 'correlation': lc['correlation'],
                         'evidence_ids': [eid], 'note': lc['reason']})
    eid = f'E{len(evidence)+1}'
    evidence.append({'id': eid, 'market': None, 'type': 'threshold_sensitivity', 'month': None,
                     'text': (f"Premier marché selon le seuil : 6 pts → {sens.leader_threshold_6 or 'aucun'} ; "
                              f"8 pts → {sens.leader_threshold_8 or 'aucun'} ; 12 pts → {sens.leader_threshold_12 or 'aucun'}. "
                              f"Meneur stable : {'oui' if sens.same_leader_all_thresholds else 'non'}."),
                     'source_url': None, 'query': None})
    if len(leaders) > 1:
        limitations.append(f"Premiers marchés ex æquo ({', '.join(leaders)}) : aucun meneur désigné.")
    if not bool(sens.same_leader_all_thresholds):
        limitations.append('Le premier marché change selon le seuil : candidat meneur non stable.')
    if bool(s.early_boundary_flag_any):
        limitations.append('Signal dès le début de la fenêtre 2019 : le démarrage réel peut être antérieur.')
    if bool(s.queries_differ_between_countries):
        limitations.append('Les requêtes diffèrent entre pays : comparaison à vérifier.')
    if not first:
        limitations.append(f'Aucun signal de hausse confirmé avant {as_of_month}.')
    return {**base,
            'lead_market_candidate': ({'market': lead, 'first_signal_month': first,
                                       'stable_across_thresholds': bool(sens.same_leader_all_thresholds),
                                       'status': 'candidat, non causal'} if lead else None),
            'first_signals': first_signals, 'lags': lags, 'evidence': evidence, 'limitations': limitations}
