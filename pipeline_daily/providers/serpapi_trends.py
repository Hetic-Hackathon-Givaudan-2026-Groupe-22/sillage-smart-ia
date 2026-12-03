"""Connecteur Google Trends via un fournisseur sous licence (SerpApi).

Principe de compatibilité avec les modèles gelés :
- on ne choisit pas de nouvelles requêtes : chaque série est re-téléchargée avec la
  *même recette* que l'export d'origine du GT150 (mêmes termes, même pays, même groupe
  de comparaison à 5 termes, même début de fenêtre), seule la fin de fenêtre avance ;
- les mois marqués ``partial_data`` (mois en cours) sont écartés ;
- les valeurs ne sont jamais ajoutées au GT150 gelé : elles forment un snapshot
  complet, avec son propre périmètre de normalisation, contrôlé ensuite par
  ``pipeline_daily.releases``.

La clé API est lue dans ``SERPAPI_API_KEY`` et n'est jamais écrite sur disque :
``source_url`` pointe vers l'URL Google Trends équivalente, pas vers l'appel payant.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlencode, urlparse
from urllib.request import Request, urlopen

ENDPOINT = 'https://serpapi.com/search.json'
PROVIDER = 'licensed_api'          # valeur autorisée par pipeline_daily.collector
FIRST_MONTH = '2019-01'            # début de la fenêtre 94 mois utilisée par M2/M3/M4
FIELDS = ['topic_id', 'country_iso2', 'period_start', 'value', 'normalization_scope',
          'source_url', 'collected_at', 'provider', 'is_synthetic']


class ProviderUnavailable(RuntimeError):
    """Source indisponible (clé absente, quota, réseau, réponse invalide)."""


@dataclass(frozen=True)
class Recipe:
    geo: str
    terms: tuple[str, ...]
    window_start: str              # YYYY-MM-DD, identique à l'export d'origine
    series: tuple[tuple[str, str], ...]   # (topic_id, terme) servis par cette requête


def last_complete_month(today: date) -> str:
    y, m = today.year, today.month - 1
    if m == 0:
        y, m = y - 1, 12
    return f'{y:04d}-{m:02d}'


def _month_end(month: str) -> str:
    y, m = int(month[:4]), int(month[5:7])
    nxt = date(y + (m == 12), 1 if m == 12 else m + 1, 1)
    return date.fromordinal(nxt.toordinal() - 1).isoformat()


def recipes_from_frozen(gt_csv: Path, topics: set[str] | None = None,
                        markets: set[str] | None = None) -> list[Recipe]:
    """Reconstitue les requêtes d'origine à partir des URL sources du GT150 gelé."""
    seen: dict[tuple, dict] = {}
    with gt_csv.open(encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            topic, geo = row['topic_id'], row['country_iso2'].upper()
            if topics and topic not in topics:
                continue
            if markets and geo not in markets:
                continue
            q = parse_qs(urlparse(row['source_url']).query)
            window = (q.get('date') or [''])[0].split(' ')
            terms = tuple(t.strip() for t in (q.get('q') or [''])[0].split(',') if t.strip())
            if len(window) != 2 or not terms or (q.get('geo') or [''])[0].upper() != geo:
                raise ValueError(f'Recette GT150 illisible pour {topic}/{geo}')
            if row['query_original'] not in terms:
                raise ValueError(f'Terme {row["query_original"]!r} absent de la recette {topic}/{geo}')
            key = (geo, terms, window[0])
            seen.setdefault(key, {})[topic] = row['query_original']
    return [Recipe(geo, terms, start, tuple(sorted(series.items())))
            for (geo, terms, start), series in sorted(seen.items())]


def google_trends_url(r: Recipe, end: str) -> str:
    return ('https://trends.google.com/trends/explore?date='
            + quote(f'{r.window_start} {end}') + '&geo=' + r.geo + '&q=' + quote(','.join(r.terms)))


def _get_json(params: dict, timeout: float, retries: int) -> dict:
    url = ENDPOINT + '?' + urlencode(params)
    last = None
    for attempt in range(retries + 1):
        try:
            with urlopen(Request(url, headers={'Accept': 'application/json'}), timeout=timeout) as resp:
                data = json.loads(resp.read().decode('utf-8'))
            if data.get('error'):
                raise ProviderUnavailable('SerpApi : ' + str(data['error'])[:200])
            return data
        except HTTPError as e:
            last = f'HTTP {e.code}'
            if e.code in (401, 403):
                raise ProviderUnavailable('Clé SerpApi refusée') from e
        except (URLError, TimeoutError, json.JSONDecodeError) as e:
            last = type(e).__name__
        time.sleep(min(30, 2 ** attempt))
    raise ProviderUnavailable(f'SerpApi injoignable ({last})')


def parse_timeseries(data: dict, terms: tuple[str, ...], start_month: str, end_month: str) -> dict[str, dict[str, float]]:
    """Renvoie {terme: {YYYY-MM: valeur}} pour les mois complets de la fenêtre."""
    timeline = (data.get('interest_over_time') or {}).get('timeline_data')
    if not timeline:
        raise ProviderUnavailable('Réponse sans interest_over_time.timeline_data')
    out: dict[str, dict[str, float]] = {t: {} for t in terms}
    for point in timeline:
        if point.get('partial_data'):
            continue                      # mois non terminé : jamais conservé
        ts = datetime.fromtimestamp(int(point['timestamp']), tz=timezone.utc)
        month = f'{ts.year:04d}-{ts.month:02d}'
        if not start_month <= month <= end_month:
            continue
        values = point.get('values') or []
        if len(values) != len(terms):
            raise ProviderUnavailable('Nombre de valeurs différent du nombre de termes')
        for term, v in zip(terms, values):
            if v.get('query') and v['query'] != term:
                raise ProviderUnavailable(f'Ordre des termes inattendu : {v.get("query")}')
            raw = v.get('extracted_value', v.get('value'))
            out[term][month] = float(str(raw).replace('<1', '0'))
    return out


def fetch_snapshot(gt_csv: Path, inbox: Path, today: date | None = None,
                   topics: set[str] | None = None, markets: set[str] | None = None,
                   api_key: str | None = None, pause_s: float = 1.0,
                   timeout: float = 60.0, retries: int = 2) -> dict:
    """Télécharge un snapshot complet et l'écrit dans l'inbox du collecteur.

    N'écrit rien si une seule requête échoue : pas de snapshot partiel.
    """
    api_key = api_key if api_key is not None else os.getenv('SERPAPI_API_KEY', '')
    if not api_key:
        raise ProviderUnavailable('SERPAPI_API_KEY absente : acquisition automatique impossible')
    today = today or datetime.now(timezone.utc).date()
    end_month = last_complete_month(today)
    end = _month_end(end_month)
    recipes = recipes_from_frozen(gt_csv, topics, markets)
    if not recipes:
        raise ValueError('Aucune série à collecter')
    rows = []
    for i, r in enumerate(recipes):
        data = _get_json({'engine': 'google_trends', 'data_type': 'TIMESERIES', 'q': ','.join(r.terms),
                          'geo': r.geo, 'date': f'{r.window_start} {end}', 'tz': '0',
                          'api_key': api_key}, timeout, retries)
        series = parse_timeseries(data, r.terms, FIRST_MONTH, end_month)
        url = google_trends_url(r, end)
        scope = 'gt_auto_' + hashlib.sha256(f'{r.geo}|{",".join(r.terms)}|{r.window_start}|{end}'
                                            .encode()).hexdigest()[:16]
        for topic, term in r.series:
            for month, value in sorted(series[term].items()):
                rows.append({'topic_id': topic, 'country_iso2': r.geo, 'period_start': month,
                             'value': f'{value:g}', 'normalization_scope': scope, 'source_url': url,
                             'collected_at': today.isoformat(), 'provider': PROVIDER,
                             'is_synthetic': 'false'})
        if pause_s and i + 1 < len(recipes):
            time.sleep(pause_s)
    inbox.mkdir(parents=True, exist_ok=True)
    target = inbox / f'gt_auto_{end_month}_{today.isoformat()}.csv'
    tmp = target.with_suffix('.part')
    with tmp.open('w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    tmp.replace(target)
    return {'status': 'FETCHED', 'file': target.name, 'requests': len(recipes),
            'observations': len(rows), 'last_complete_month': end_month,
            'provider': 'serpapi_google_trends', 'recipes_from': gt_csv.name}
