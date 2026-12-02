"""Tests Agent 2 (M4). Données réelles GT150 du dépôt ; Qwen simulé (aucun appel réseau).
    py -3.12 -m pytest agent2_m4/tests -q
"""
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from agent2_m4 import engine, llm
from agent2_m4.router import router
from agent2_m4.settings import Settings

pytestmark = pytest.mark.skipif(not Settings.from_env().gt.is_file(), reason='GT150 absent')
app = FastAPI(); app.include_router(router)
client = TestClient(app)
CONTRACT = {'schema_version', 'topic_id', 'as_of_month', 'markets_analyzed', 'lead_market_candidate', 'lags',
            'evidence', 'limitations', 'causality_claimed', 'human_decision_required'}


# (1) entrées réelles valides + (6) format JSON
def test_contrat_json_cas_reel():
    r = client.post('/v1/agent2/analyze', json={'topic_id': 'pistachio'})
    assert r.status_code == 200
    d = r.json()
    assert CONTRACT <= set(d)
    assert d['causality_claimed'] is False and d['human_decision_required'] is True
    assert d['lead_market_candidate']['market'] == 'JP' and d['lead_market_candidate']['first_signal_month'] == '2020-03'
    ids = {e['id'] for e in d['evidence']}
    for lag in d['lags']:
        assert lag['unit'] and set(lag['evidence_ids']) <= ids
    json.dumps(d)


def test_ex_aequo_ou_instable_signale():
    d = engine.analyze('dubai_chocolate')
    assert d['lead_market_candidate']['market'] == 'AE'
    assert d['lead_market_candidate']['stable_across_thresholds'] is False
    assert any('selon le seuil' in l for l in d['limitations'])


# (2) as-of : aucune information postérieure
def test_as_of_sans_fuite():
    full = engine.analyze('dubai_chocolate')
    cut = engine.analyze('dubai_chocolate', '2024-07')
    assert cut['data_provenance']['last_month_used'] <= '2024-07'
    assert cut['data_provenance']['rows_after_as_of_used'] == 0
    for fs in cut['first_signals']:
        assert fs['first_signal_month'] is None or fs['first_signal_month'] <= '2024-07'
    fr_full = next(f for f in full['first_signals'] if f['market'] == 'FR')['first_signal_month']
    fr_cut = next(f for f in cut['first_signals'] if f['market'] == 'FR')['first_signal_month']
    assert fr_full == '2024-10' and fr_cut is None


def test_as_of_invalide():
    assert client.post('/v1/agent2/analyze', json={'topic_id': 'matcha', 'as_of_month': '2027-01'}).status_code == 422


# (3) marché ou série absente
def test_sujet_inconnu_et_marche_absent():
    assert client.post('/v1/agent2/analyze', json={'topic_id': 'tiramisu_inconnu'}).status_code == 404
    d = engine.analyze('dubai_chocolate')
    assert 'US' not in d['markets_analyzed'] and any(x['market'] == 'US' for x in d['markets_excluded'])


def test_trop_peu_de_mois_aucune_comparaison():
    d = engine.analyze('matcha', '2020-06')    # 18 mois < 24
    assert d['markets_analyzed'] == [] and d['lead_market_candidate'] is None and d['lags'] == []


# (4) corrélation non causale : même forte, jamais présentée comme une cause
def test_correlation_jamais_causale():
    import pandas as pd
    t = pd.Series(range(60), dtype=float)
    a = pd.Series([float(i % 12) for i in range(60)], index=t.index)
    b = a.shift(2).fillna(0)                     # même saisonnalité, décalée : corrélée sans être causale
    lc = engine._lagged_corr(a, b)
    assert lc['lag_months'] == 2 and lc['correlation'] > 0.9
    res = engine.analyze('pistachio')
    assert res['causality_claimed'] is False and res['lead_market_candidate']['status'] == 'candidat, non causal'
    assert llm.check('Le Japon a provoqué la hausse en France [E1].', res)


# (5) stabilité / reproductibilité
def test_resultat_stable():
    assert engine.analyze('yuzu') == engine.analyze('yuzu')


# Qwen simulé
def _fake(answers):
    it = iter(answers)
    return lambda cfg, messages: next(it)


def test_qwen_reponse_valide(monkeypatch):
    good = ('Le premier signal observé est au Japon en 2020-03 [E1]. Les Émirats arabes unis suivent en 2020-04 [E2]. '
            'La France apparaît en 2024-04 [E4]. Limites : aucune causalité [E1].')
    monkeypatch.setattr(llm, '_call', _fake([good]))
    out = llm.explain(engine.analyze('pistachio'))
    assert out['llm_used'] and out['llm_calls'] == 1 and 'E1' in out['citations']


def test_qwen_invente_puis_repli(monkeypatch):
    bad = 'La France a lancé la tendance en 2019-05 [E9], ce qui a provoqué la hausse [E99].'
    monkeypatch.setattr(llm, '_call', _fake([bad, bad]))
    out = llm.explain(engine.analyze('pistachio'))
    assert out['llm_used'] is False and out['llm_calls'] == 2
    assert 'causalité' in out['reason'] and 'E99' in out['reason']
    assert '[E1]' in out['text']                 # repli déterministe cité


def test_qwen_mauvais_couple_pays_mois(monkeypatch):
    swap = 'La France a eu son premier signal en 2020-03 [E1]. Limites : aucune causalité [E1].'
    ok = 'Le Japon a eu le premier signal en 2020-03 [E1]. Limites : aucune causalité [E1].'
    monkeypatch.setattr(llm, '_call', _fake([swap, ok]))
    out = llm.explain(engine.analyze('pistachio'))
    assert out['llm_used'] and out['llm_calls'] == 2


def test_qwen_indisponible(monkeypatch):
    def boom(cfg, messages): raise ConnectionError('Ollama éteint')
    monkeypatch.setattr(llm, '_call', boom)
    out = llm.explain(engine.analyze('pistachio'))
    assert out['llm_used'] is False and 'Ollama' in out['reason']


def test_health():
    d = client.get('/v1/agent2/health').json()
    assert d['status'] == 'ok' and d['topics'] == 147 and d['causality_claimed'] is False


def test_qwen_melange_correlation_et_premier_signal(monkeypatch):
    # erreur réelle observée le 02/12 : lag de corrélation (6) présenté comme l'écart JP → FR (49 mois)
    bad = ("Un décalage observé de six mois est noté entre ce signal japonais et celui de la France (FR) "
           "confirmée en 2024-04, avec une corrélation mesurée à 0,35 [E6]. Limites : aucune causalité [Limite].")
    res = engine.analyze('pistachio')
    probs = llm.check(bad, res)
    assert any('corrélation mélangée' in p for p in probs)
    assert any('[Limite]' in p for p in probs)


def test_ecart_premier_signal_dans_les_preuves():
    res = engine.analyze('pistachio')
    fr = next(e for e in res['evidence'] if e['type'] == 'first_confirmed_rise' and e['market'] == 'FR')
    assert '49 mois calendaires' in fr['text']


def test_mois_en_lettres_et_limites_citees():
    # textes réels de Qwen du 02/12 : « juin 2024 » était refusé à tort ; [Limite] refusé, [L1] accepté
    b = engine.analyze('dubai_chocolate')
    ok = ("Le premier signal de hausse est apparu en juin 2024 [E1]. La Corée du Sud suit en juillet 2024, "
          "soit 1 mois après [E2]. Limites : aucune causalité [L1].")
    assert llm.check(ok, b) == []
    assert llm.check("En France le premier signal date de juin 2024 [E4].", b) == ['mois 2024-06 associé à tort à FR']
    d = engine.analyze('dalgona_coffee')
    assert any('coordonn' in p for p in llm.check('Diffusion coordonnée entre les pays en 2020-04 [E1].', d))


def test_stabilite_du_meneur_controlee():
    # texte réel de Qwen du 02/12 (dubai_chocolate) : AE présenté comme stable alors que le meneur change à 12 pts
    b = engine.analyze('dubai_chocolate')
    bad = ("Le marché AE demeure le seul candidat meneur stable selon les seuils de six, huit et douze points, "
           "bien que l'analyse indique qu'aucun meneur n'est stable au sens strict [E8].")
    assert any('stable' in p for p in llm.check(bad, b))
    ok = "Le marché AE est candidat meneur, mais il change selon le seuil : à 12 points, AE et KR sont ex æquo [E8]."
    assert not any('stable' in p for p in llm.check(ok, b))
    p = engine.analyze('pistachio')
    assert llm.check('Le Japon est le candidat meneur stable selon les seuils de 6, 8 et 12 points [E1].', p) == []
