"""Recette du cycle autonome : deux cycles consécutifs, doublons, source indisponible,
période incompatible, reprise après erreur.

Le fournisseur est simulé : il rejoue les valeurs RÉELLES du GT150 gelé (2019-01 → 2026-10)
et ajoute un mois 2026-11 de TEST (dernière valeur répétée) pour exercer le passage à un
nouveau mois. Ce mois de test n'est jamais présenté comme une observation réelle et
n'existe que dans un dossier temporaire.
"""
from __future__ import annotations

import csv
import json
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from pipeline_daily import releases
from pipeline_daily.providers import serpapi_trends as prov

ROOT = Path(__file__).resolve().parents[2]
FROZEN = releases.FROZEN_GT
MODELS = ROOT / 'M2/SILLAGE_M2_V4/v43/runs/v43_dev_001/01_models/modele_v43.joblib'
need_assets = pytest.mark.skipif(not (FROZEN.is_file() and MODELS.is_file()),
                                 reason='artefacts gelés absents (voir docs/ASSETS_ET_REPRODUCTIBILITE.md)')
TODAY = date(2026, 12, 3)


def _frozen_values():
    vals = {}
    with FROZEN.open(encoding='utf-8-sig', newline='') as f:
        for r in csv.DictReader(f):
            vals.setdefault((r['country_iso2'], r['query_original']), {})[r['period_start'][:7]] = float(r['value'])
    return vals


def fake_provider(monkeypatch, *, test_month=True, scale=1.0, break_topic=None, fail=False):
    vals = _frozen_values()
    calls = []

    def fake(params, timeout, retries):
        calls.append(params)
        if fail:
            raise prov.ProviderUnavailable('SerpApi injoignable (TEST)')
        assert 'api_key' in params and params['data_type'] == 'TIMESERIES'
        terms = params['q'].split(',')
        geo = params['geo']
        months = [m for m in sorted({m for t in terms for m in vals.get((geo, t), {})})]
        if test_month:
            months.append('2026-11')
        timeline = []
        for m in months + ['2026-12']:
            values = []
            for t in terms:
                s = vals.get((geo, t), {})
                v = s.get(m, s[max(s)] if s else 0.0) * scale
                if break_topic and t == break_topic:
                    v = (hash((m, t)) % 100)
                values.append({'query': t, 'value': str(round(v)), 'extracted_value': round(v)})
            ts = int(datetime(int(m[:4]), int(m[5:]), 1, tzinfo=timezone.utc).timestamp())
            point = {'date': m, 'timestamp': str(ts), 'values': values}
            if m == '2026-12':
                point['partial_data'] = True          # mois en cours : doit être ignoré
            timeline.append(point)
        return {'interest_over_time': {'timeline_data': timeline}}

    monkeypatch.setattr(prov, '_get_json', fake)
    monkeypatch.setattr(prov.time, 'sleep', lambda s: None)
    monkeypatch.setenv('SERPAPI_API_KEY', 'test-key-not-real')
    return calls


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv('SILLAGE_PIPELINE_DATA', str(tmp_path))
    monkeypatch.delenv('SILLAGE_RELEASES_DIR', raising=False)
    from agent1_release import models_runtime
    from agent2_m4 import engine
    models_runtime.get_frozen_runtime.cache_clear()
    engine.dataset.cache_clear()
    return tmp_path


def test_last_complete_month():
    assert prov.last_complete_month(date(2026, 12, 3)) == '2026-11'
    assert prov.last_complete_month(date(2027, 1, 1)) == '2026-12'


@need_assets
def test_recipes_reproduce_frozen_exports():
    r = prov.recipes_from_frozen(FROZEN)
    assert len(r) == 261                      # 261 requêtes d'origine, 636 séries
    assert sum(len(x.series) for x in r) == 636
    assert all(1 <= len(x.terms) <= 5 for x in r)


def test_missing_key_is_provider_unavailable(tmp_path, monkeypatch):
    monkeypatch.delenv('SERPAPI_API_KEY', raising=False)
    with pytest.raises(prov.ProviderUnavailable):
        prov.fetch_snapshot(tmp_path / 'gt.csv', tmp_path / 'inbox', today=TODAY)


@need_assets
def test_two_autonomous_cycles_then_errors(workspace, monkeypatch):
    import sillage_daily_cycle as cycle
    calls = fake_provider(monkeypatch)

    # Cycle 1 : acquisition automatique -> contrôle -> release 2026-11 -> M1 -> M2/M3 -> M4 -> M5
    c1 = cycle.run_cycle(today=TODAY)
    assert c1['status'] == 'SUCCESS', c1.get('error')
    assert c1['steps']['acquisition']['status'] == 'FETCHED' and len(calls) == 261
    assert c1['steps']['release'][0]['status'] == 'PUBLISHED'
    assert c1['as_of_month'] == '2026-11' and releases.latest() == '2026-11'
    assert c1['m1']['n_events_recent'] > 0
    assert c1['agent1']['mode'] == 'DYNAMIC_FROZEN_INFERENCE'
    assert c1['agent1']['audit']['data_release']['as_of_month'] == '2026-11'
    assert all(r['as_of_month'] == '2026-11' for r in c1['agent1']['results'])
    assert all(v.get('as_of_month') == '2026-11' for v in c1['agent2'].values())
    assert all(v.get('as_of_month') == '2026-11' for v in c1['agent3'].values())
    rel = json.loads((workspace / 'releases/2026-11/release.json').read_text(encoding='utf-8'))
    assert rel['checks']['series_compatible'] >= 0.9 * rel['checks']['series_expected']

    # Cycle 2 le même jour : rien de nouveau -> aucun appel fournisseur, aucun recalcul
    c2 = cycle.run_cycle(today=TODAY)
    assert c2['steps']['acquisition']['status'] == 'UP_TO_DATE' and len(calls) == 261
    assert c2['status'] == 'UP_TO_DATE_NO_RECOMPUTE'
    assert cycle.latest_cycle()['run_id'] == c1['run_id']

    # Doublon : le même export redéposé n'est pas réimporté
    archived = next((workspace / 'archive').glob('*.csv'))
    (workspace / 'inbox' / 'copie.csv').write_bytes(archived.read_bytes())
    c3 = cycle.run_cycle(today=TODAY, provider='none')
    assert c3['steps']['import']['new_observations'] == 0 and 'copie.csv' in c3['steps']['import']['unchanged_files']

    # L'API restitue le dernier cycle et sa date
    from fastapi.testclient import TestClient
    import sillage_api
    client = TestClient(sillage_api.app)
    latest = client.get('/v1/sillage/latest').json()
    assert latest['run_id'] == c1['run_id'] and latest['as_of_month'] == '2026-11'
    r0 = latest['results'][0]
    a = client.post('/v1/sillage/analyze', json={'topic_id': r0['topic_id'], 'country_iso2': r0['country_iso2'],
                                                 'markets': [r0['country_iso2']]})
    assert a.status_code == 200
    body = a.json()
    assert body['as_of_month'] == '2026-11' and body['agent1']['cycle_run_id'] == c1['run_id']


@need_assets
def test_provider_unavailable_keeps_last_results(workspace, monkeypatch):
    import sillage_daily_cycle as cycle
    fake_provider(monkeypatch, fail=True)
    c = cycle.run_cycle(today=TODAY)
    assert c['steps']['acquisition']['status'] == 'PROVIDER_UNAVAILABLE'
    assert c['as_of_month'] == '2026-10'            # repli sur la dernière donnée validée
    assert 'warning' in c


@need_assets
def test_incompatible_period_rejected(workspace, monkeypatch):
    import sillage_daily_cycle as cycle
    # Pas de nouveau mois complet : le snapshot ne couvre que la période gelée
    fake_provider(monkeypatch, test_month=False)
    c = cycle.run_cycle(today=TODAY)
    assert c['steps']['release'][0]['status'] == 'REJECTED_NOT_NEWER_THAN_FROZEN'
    assert releases.latest() == '2026-10'


@need_assets
def test_incoherent_series_excluded_not_used(workspace, monkeypatch):
    import sillage_daily_cycle as cycle
    fake_provider(monkeypatch, break_topic='matcha')
    c = cycle.run_cycle(today=TODAY)
    rel = c['steps']['release'][0]
    assert rel['status'] == 'PUBLISHED'
    bad = [x for x in rel['excluded_series'] if x['topic_id'] == 'matcha']
    assert bad and all(x['reason'].startswith('INCOHERENT_AVEC_GT150') for x in bad)


@need_assets
def test_restart_after_error(workspace, monkeypatch):
    import sillage_daily_cycle as cycle
    fake_provider(monkeypatch)
    real = cycle.run_m1

    def crash(*a, **k):
        raise RuntimeError('panne simulée pendant M1')
    monkeypatch.setattr(cycle, 'run_m1', crash)
    c1 = cycle.run_cycle(today=TODAY)
    assert c1['status'] == 'FAILED' and cycle.latest_cycle() is None
    monkeypatch.setattr(cycle, 'run_m1', real)
    c2 = cycle.run_cycle(today=TODAY)          # reprise : snapshot et release déjà présents
    assert c2['status'] == 'SUCCESS' and c2['as_of_month'] == '2026-11'
    assert c2['steps']['import']['new_observations'] == 0
