"""Métriques descriptives de l'Agent 2 sur les 147 aliments GT150 (aucune précision : pas de vérité terrain).
    py -3.12 -m agent2_m4.scripts.metriques   →  agent2_m4/docs/METRIQUES_AGENT2.json
"""
import json
import time
from collections import Counter
from pathlib import Path

from agent2_m4 import engine


def main(as_of='2026-10'):
    t0 = time.time()
    res = [engine.analyze(t, as_of) for t in engine.dataset()['topics']]
    dt = time.time() - t0
    lead = [r['lead_market_candidate'] for r in res]
    corr = [l for r in res for l in r['lags'] if l['method'] == 'lagged_correlation']
    m = {'schema_version': engine.SCHEMA_VERSION, 'as_of_month': as_of, 'n_topics': len(res),
         'gt150_sha256_check': engine.dataset()['sha_status'],
         'topics_with_2plus_markets': sum(len(r['markets_analyzed']) >= 2 for r in res),
         'topics_with_unique_lead_candidate': sum(l is not None for l in lead),
         'topics_lead_stable_across_thresholds': sum(bool(l and l['stable_across_thresholds']) for l in lead),
         'lead_candidate_by_market': dict(Counter(l['market'] for l in lead if l)),
         'first_signal_lags_computed': sum(1 for r in res for l in r['lags'] if l['method'] == 'first_signal' and l['lag_months'] is not None),
         'lagged_correlations_tested': len(corr),
         'lagged_correlations_retained_r_ge_0_30': sum(l['lag_months'] is not None for l in corr),
         'rows_after_as_of_used_total': sum(r['data_provenance']['rows_after_as_of_used'] for r in res),
         'causality_claimed_any': any(r['causality_claimed'] for r in res),
         'mean_compute_seconds_per_topic': round(dt / len(res), 3),
         'validation': 'aucune vérité terrain de propagation : pas de précision ni de rappel calculés'}
    out = Path(__file__).resolve().parents[1]/'docs'/'METRIQUES_AGENT2.json'
    out.write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(m, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
