"""Cycle quotidien autonome SILLAGE : acquisition → contrôle → M1 → M2/M3 → M4 → M5 → sauvegarde.

Lancé chaque jour par ``sillage_collection_job.py`` (tâche planifiée 09:00).

1. Acquisition : si une clé fournisseur autorisée est configurée et qu'un nouveau mois
   complet existe, le connecteur re-télécharge les séries avec les recettes du GT150.
2. Contrôle + historisation : ``pipeline_daily.collector`` (schéma, provenance, doublons, SHA-256).
3. Compatibilité temporelle : ``pipeline_daily.releases`` publie (ou refuse) la release du mois.
4. M1 : le détecteur statistique d'origine (``M1/sillage/pipeline.py``) tourne sur la release.
5. M2/M3 : ``POST /v1/agent1/run`` avec les événements M1 récents (modèles gelés, aucun réentraînement).
6. M4 : ``POST /v1/agent2/analyze`` ; M5 : ``POST /v1/agent3/report`` pour chaque concept signalé.
7. Sauvegarde : ``pipeline_daily/data/cycles/<run_id>/cycle.json`` + table ``cycles`` ;
   l'orchestrateur lit le dernier cycle réussi.

Les étapes passent par l'unique FastAPI (en interne, sans réseau) : aucune seconde API.
Idempotent : un cycle déjà calculé pour la même release n'est pas recalculé (sauf --force).
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import traceback
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'pipeline_daily/data'
MARKETS = ['FR', 'US', 'JP', 'KR', 'AE']


def data_dir() -> Path:
    return Path(os.getenv('SILLAGE_PIPELINE_DATA', str(DATA))).resolve()


def cycles_dir() -> Path:
    return data_dir() / 'cycles'


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
    tmp.replace(path)


# --------------------------------------------------------------------------- stockage
def _db(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.execute('''CREATE TABLE IF NOT EXISTS cycles (
        run_id TEXT PRIMARY KEY, started_utc TEXT NOT NULL, finished_utc TEXT,
        status TEXT NOT NULL, as_of_month TEXT, data_sha256 TEXT, n_topics INTEGER,
        n_results INTEGER, result_path TEXT, error TEXT)''')
    return con


def latest_cycle() -> dict | None:
    """Dernier cycle réussi (lu par l'orchestrateur)."""
    p = cycles_dir() / 'latest.json'
    if not p.is_file():
        return None
    ptr = json.loads(p.read_text(encoding='utf-8'))
    f = cycles_dir() / ptr['run_id'] / 'cycle.json'
    return json.loads(f.read_text(encoding='utf-8')) if f.is_file() else None


def agent1_result(topic_id: str, country: str, as_of: str) -> dict | None:
    c = latest_cycle()
    if not c or c.get('as_of_month') != as_of:
        return None
    for r in c['agent1'].get('results', []):
        if r.get('topic_id') == topic_id and r.get('country_iso2') == country:
            return {**r, 'cycle_run_id': c['run_id'], 'cycle_finished_utc': c['finished_utc']}
    return None


# --------------------------------------------------------------------------- M1
def run_m1(release_csv: Path, out_dir: Path, as_of: str, recent_months: int) -> dict:
    sys.path.insert(0, str(ROOT / 'M1'))
    import pandas as pd
    from sillage import __version__ as m1_version
    from sillage.pipeline import DetectionConfig, detect
    g = pd.read_csv(release_csv, encoding='utf-8-sig')
    long = pd.DataFrame({'ingredient': g.topic_id, 'country': g.country_iso2,
                         'source': 'google_trends_' + g.source.astype(str).str.replace('google_trends_', '', regex=False),
                         'metric': 'search_interest_index', 'normalization_scope': g.normalization_scope_id,
                         'date': g.period_start.astype(str).str[:10], 'value': g.value.astype(float),
                         'is_synthetic': False, 'source_url': g.source_url})
    cfg = DetectionConfig(frequency='monthly')     # paramètres d'origine (fiche modèle M1 v0.3)
    _, signals, series = detect(long, cfg)
    first = (pd.Period(as_of, 'M') - (recent_months - 1)).strftime('%Y-%m')
    recent = signals[signals.date.str[:7] >= first] if len(signals) else signals
    events = [{'topic_id': r.ingredient, 'country_iso2': r.country, 'event_date': r.date,
               'source': r.source, 'is_new_emergence': True, 'is_synthetic': False,
               'robust_z': r.robust_z, 'growth_lag': r.growth_lag, 'normalization_scope': r.normalization_scope}
              for r in recent.itertuples()]
    out_dir.mkdir(parents=True, exist_ok=True)
    signals.to_csv(out_dir / 'm1_signals_all.csv', index=False, encoding='utf-8-sig')
    return {'model_version': f'M1-statistical-baseline-{m1_version}', 'parameters': cfg.__dict__,
            'n_series': len(series), 'n_events_total': len(signals), 'recent_window': [first, as_of],
            'n_events_recent': len(events), 'events': events,
            'topics': sorted({e['topic_id'] for e in events})}


# --------------------------------------------------------------------------- API interne
def _client():
    from fastapi.testclient import TestClient
    import sillage_api
    return TestClient(sillage_api.app)


def _headers() -> dict:
    h = {}
    key = os.getenv('SILLAGE_SHARED_API_KEY') or os.getenv('SILLAGE_AGENT1_API_KEY') or ''
    if key:
        h['x-sillage-api-key'] = key
    return h


def _post(client, path, payload, stage):
    r = client.post(path, json=payload, headers=_headers())
    if r.status_code != 200:
        raise RuntimeError(f'{stage} : HTTP {r.status_code} {r.text[:400]}')
    return r.json()


# --------------------------------------------------------------------------- cycle
def run_cycle(today: date | None = None, provider: str = 'auto', force: bool = False,
              recent_months: int | None = None) -> dict:
    from pipeline_daily import releases
    from pipeline_daily.collector import import_new
    from pipeline_daily.providers import serpapi_trends as gt_provider

    today = today or datetime.now(timezone.utc).date()
    recent_months = recent_months or int(os.getenv('SILLAGE_M1_RECENT_MONTHS', '6'))
    d = data_dir()
    run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    out = cycles_dir() / run_id
    con = _db(d / 'snapshots.sqlite3')
    started = _now()
    con.execute('INSERT INTO cycles(run_id,started_utc,status) VALUES (?,?,?)', (run_id, started, 'RUNNING'))
    con.commit()
    report: dict = {'schema_version': 'sillage_daily_cycle_v1', 'run_id': run_id, 'started_utc': started,
                    'steps': {}, 'retrain_models': False}
    try:
        # 1. acquisition automatique
        target = gt_provider.last_complete_month(today)
        if provider == 'none':
            acq = {'status': 'SKIPPED_PROVIDER_DISABLED'}
        elif releases.latest() >= target:
            acq = {'status': 'UP_TO_DATE', 'last_complete_month': target, 'latest_release': releases.latest()}
        else:
            try:
                if provider == 'browser':
                    from pipeline_daily.providers import browser_trends
                    acq = browser_trends.fetch_snapshot(releases.frozen_gt(), d / 'inbox', today=today)
                else:
                    acq = gt_provider.fetch_snapshot(releases.frozen_gt(), d / 'inbox', today=today)
            except gt_provider.ProviderUnavailable as e:
                acq = {'status': 'PROVIDER_UNAVAILABLE', 'error': str(e), 'last_complete_month': target}
        report['steps']['acquisition'] = acq

        # 2. contrôle + historisation
        (d / 'inbox').mkdir(parents=True, exist_ok=True)
        imp = import_new(d / 'inbox', d / 'snapshots.sqlite3', d / 'archive')
        report['steps']['import'] = imp

        # 3. compatibilité temporelle -> release
        builds = []
        con.execute('CREATE TABLE IF NOT EXISTS release_attempts (snapshot_sha256 TEXT PRIMARY KEY, status TEXT NOT NULL)')
        pending = con.execute('SELECT s.sha256 FROM snapshots s LEFT JOIN release_attempts a ON s.sha256=a.snapshot_sha256 WHERE a.snapshot_sha256 IS NULL ORDER BY s.ingested_utc,s.sha256').fetchall()
        for (snapshot_sha,) in pending:
            built = releases.build(d / 'snapshots.sqlite3', snapshot_sha)
            builds.append(built)
            con.execute('INSERT INTO release_attempts VALUES (?,?)', (snapshot_sha,built['status']))
            con.commit()
        report['steps']['release'] = builds or [{'status': 'NO_NEW_SNAPSHOT'}]

        as_of = releases.latest()
        data = releases.resolve(as_of)
        data_sha = data['sha256'] or releases.sha256(data['path'])
        report.update(as_of_month=as_of, data_release={'kind': data['kind'], 'sha256': data_sha,
                                                       'file': data['path'].name})
        prev = latest_cycle()
        if prev and prev.get('status') == 'SUCCESS' and prev.get('data_release', {}).get('sha256') == data_sha and not force:
            report['status'] = 'UP_TO_DATE_NO_RECOMPUTE'
            report['latest_cycle_run_id'] = prev['run_id']
        else:
            # 4. M1
            m1 = run_m1(data['path'], out, as_of, recent_months)
            report['m1'] = {k: v for k, v in m1.items() if k != 'events'}
            client = _client()
            # No signal is a valid observation, not an inference error.
            a1 = (_post(client, '/v1/agent1/run', {'as_of_month': as_of, 'm1_events': m1['events']}, 'AGENT1')
                  if m1['events'] else {'mode':'NO_RECENT_M1_EVENTS','results':[],'n_m1_topics':0,'n_market_results':0})
            # 6. M4 + M5 pour chaque concept signalé par M1
            a2, a3 = {}, {}
            for topic in sorted({r['topic_id'] for r in a1['results']}):
                try:
                    a2[topic] = _post(client, '/v1/agent2/analyze', {'topic_id': topic, 'as_of_month': as_of}, 'AGENT2')
                except RuntimeError as e:
                    a2[topic] = {'status': 'ERROR', 'error': str(e)}
                try:
                    a3[topic] = _post(client, '/v1/agent3/report', {
                        'topic_id': topic, 'markets': MARKETS, 'as_of_month': as_of,
                        'question': f'Contexte de la tendance {topic} au {as_of}.',
                        'use_llm': False, 'strict_historical': True, 'top_k': 5}, 'AGENT3')
                except RuntimeError as e:
                    a3[topic] = {'status': 'ERROR', 'error': str(e)}
            failures = [f'{name}:{topic}' for name,results in [('M4',a2),('M5',a3)] for topic,v in results.items()
                        if v.get('status') == 'ERROR' or v.get('topic_id') != topic or v.get('as_of_month') != as_of]
            report.update(status='PARTIAL_AGENT_FAILURE' if failures else 'SUCCESS', agent_failures=failures, agent1=a1, agent2=a2, agent3=a3,
                          n_topics=a1['n_m1_topics'], n_results=a1['n_market_results'])
        report['finished_utc'] = _now()
        if report['status'] == 'SUCCESS':
            _write_json(out / 'cycle.json', report)
            _write_json(cycles_dir() / 'latest.json', {'run_id': run_id, 'as_of_month': as_of,
                                                       'finished_utc': report['finished_utc']})
        else:
            _write_json(out / 'cycle.json', report)
        con.execute('UPDATE cycles SET finished_utc=?,status=?,as_of_month=?,data_sha256=?,n_topics=?,'
                    'n_results=?,result_path=? WHERE run_id=?',
                    (report['finished_utc'], report['status'], as_of, data_sha, report.get('n_topics'),
                     report.get('n_results'), str(out / 'cycle.json'), run_id))
        con.commit()
    except Exception as exc:  # le cycle suivant reprend : imports et releases sont idempotents
        report.update(status='FAILED', error=f'{type(exc).__name__}: {exc}', finished_utc=_now(),
                      traceback=traceback.format_exc()[-3000:])
        _write_json(out / 'cycle.json', report)
        con.execute('UPDATE cycles SET finished_utc=?,status=?,error=? WHERE run_id=?',
                    (report['finished_utc'], 'FAILED', report['error'], run_id))
        con.commit()
    finally:
        con.close()
    if report.get('steps', {}).get('acquisition', {}).get('status') == 'PROVIDER_UNAVAILABLE':
        report['warning'] = 'Source indisponible : résultats conservés du dernier cycle valide.'
    return report


def main():
    ap = argparse.ArgumentParser(description='Cycle quotidien autonome SILLAGE (sans réentraînement)')
    ap.add_argument('--provider', choices=['auto', 'none', 'browser'], default=os.getenv('SILLAGE_PROVIDER', 'auto'),
                    help='auto = connecteur sous licence si SERPAPI_API_KEY est définie ; none = inbox seule ; browser = export Explore autorisé, expérimental')
    ap.add_argument('--force', action='store_true', help='recalculer même si la release est inchangée')
    a = ap.parse_args()
    r = run_cycle(provider=a.provider, force=a.force)
    brief = {k: r.get(k) for k in ('run_id', 'status', 'as_of_month', 'n_topics', 'n_results', 'error', 'warning')}
    brief['acquisition'] = r.get('steps', {}).get('acquisition', {}).get('status')
    brief['release'] = [b.get('status') for b in r.get('steps', {}).get('release', [])]
    print(json.dumps(brief, ensure_ascii=False, indent=2))
    failed = r['status'] in ('FAILED','PARTIAL_AGENT_FAILURE') or brief['acquisition'] == 'PROVIDER_UNAVAILABLE' \
        or r.get('steps', {}).get('import', {}).get('rejected_files') \
        or any(str(s).startswith('REJECTED') for s in brief['release'])
    raise SystemExit(2 if failed else 0)


if __name__ == '__main__':
    main()
