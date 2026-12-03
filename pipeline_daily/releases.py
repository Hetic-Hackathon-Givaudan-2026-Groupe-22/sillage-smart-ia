"""Versions de données datées ("releases") consommées par M1–M5.

Le GT150 gelé (as_of 2026-10) reste la release de référence et n'est jamais modifié.
Un snapshot collecté automatiquement ne devient une release utilisable par les modèles
qu'après un contrôle de compatibilité temporelle explicite :

1. fenêtre mensuelle continue de 2019-01 au dernier mois complet (as_of), sans trou ;
2. un seul périmètre de normalisation par série, valeurs 0–100, aucune donnée synthétique ;
3. mêmes séries (concept × marché) et mêmes requêtes que le GT150 gelé ;
4. cohérence avec le GT150 gelé sur les mois communs : la forme de chaque série doit
   rester proche (corrélation de Pearson), sinon la série est écartée et signalée
   (changement de requête, rééchelonnement anormal, donnée fournisseur suspecte).

Une release n'est publiée que si au moins ``MIN_SERIES_SHARE`` des séries passent.
Les modèles (M2 V4.3, M3 V1/V2/V3) ne sont ni réentraînés ni modifiés : seule la
donnée d'entrée change, et chaque release porte sa propre empreinte SHA-256.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
FROZEN_GT = ROOT / 'M2/data/collecte_gt150/GT150_TECH_20261201T115640Z/csv/02_M3_M4_SERIES_94MOIS_TECH_PASS.csv'
FROZEN_AS_OF = '2026-10'
FIRST_MONTH = '2019-01'
MIN_CORR = 0.80            # cohérence de forme par série avec le GT150 gelé
MIN_SERIES_SHARE = 0.90    # part minimale de séries conformes pour publier
DATA_STATUS = 'TECHNICAL_PASS_NOT_BUSINESS_VALIDATED'
COLUMNS = ['topic_id', 'country_iso2', 'period_start', 'value', 'normalization_scope_id', 'source',
           'source_url', 'query_original', 'batch_id', 'is_synthetic', 'data_status']


def releases_dir() -> Path:
    base = os.getenv('SILLAGE_PIPELINE_DATA', str(ROOT / 'pipeline_daily/data'))
    return Path(os.getenv('SILLAGE_RELEASES_DIR', str(Path(base) / 'releases'))).resolve()


def frozen_gt() -> Path:
    return Path(os.getenv('SILLAGE_GT_CSV', str(FROZEN_GT))).expanduser().resolve()


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def _manifest(as_of: str) -> dict | None:
    p = releases_dir() / as_of / 'release.json'
    if not p.is_file():
        return None
    m = json.loads(p.read_text(encoding='utf-8'))
    return m if m.get('status') == 'PUBLISHED' else None


def available() -> list[str]:
    """Mois as_of disponibles pour les modèles (gelé + releases publiées)."""
    months = {FROZEN_AS_OF}
    d = releases_dir()
    if d.is_dir():
        months |= {p.name for p in d.iterdir() if p.is_dir() and _manifest(p.name)}
    return sorted(months)


def latest() -> str:
    return available()[-1]


def resolve(as_of: str) -> dict:
    """Fichier GT et empreinte attendue pour un as_of. ValueError si non supporté."""
    if as_of == FROZEN_AS_OF:
        return {'as_of_month': as_of, 'path': frozen_gt(), 'sha256': None, 'kind': 'FROZEN_GT150'}
    m = _manifest(as_of)
    if m is None:
        raise ValueError(f'Aucune release de données validée pour as_of_month={as_of} '
                         f'(disponibles : {", ".join(available())})')
    path = releases_dir() / as_of / m['file']
    if not path.is_file() or sha256(path) != m['sha256']:
        raise ValueError(f'Release {as_of} absente ou altérée (SHA-256)')
    return {'as_of_month': as_of, 'path': path, 'sha256': m['sha256'], 'kind': 'AUTO_RELEASE'}


def _snapshot_frame(db: Path, snapshot_sha: str) -> pd.DataFrame:
    con = sqlite3.connect(db)
    try:
        df = pd.read_sql_query('SELECT * FROM observations WHERE snapshot_sha256=?', con, params=(snapshot_sha,))
    finally:
        con.close()
    return df


def build(db: Path, snapshot_sha: str, frozen: Path | None = None) -> dict:
    """Contrôle un snapshot importé et publie la release correspondante si elle est compatible."""
    frozen = frozen or frozen_gt()
    snap = _snapshot_frame(db, snapshot_sha)
    if snap.empty:
        raise ValueError('Snapshot vide ou inconnu')
    as_of = snap.period_start.max()
    report: dict = {'snapshot_sha256': snapshot_sha, 'as_of_month': as_of, 'checks': {},
                    'created_utc': datetime.now(timezone.utc).isoformat()}
    if as_of <= FROZEN_AS_OF:
        report.update(status='REJECTED_NOT_NEWER_THAN_FROZEN',
                      reason=f'as_of {as_of} <= {FROZEN_AS_OF} : le GT150 gelé fait foi pour cette période')
        return report

    existing = _manifest(as_of)
    if existing is not None:
        resolve(as_of)  # integrity check before accepting an existing immutable month
        report.update(status='ALREADY_PUBLISHED' if existing.get('snapshot_sha256') == snapshot_sha else 'REJECTED_MONTH_ALREADY_PUBLISHED',
                      reason='Published monthly release is immutable; retain original snapshot and manifest.')
        return report

    ref = pd.read_csv(frozen, encoding='utf-8-sig', dtype={'topic_id': str, 'country_iso2': str})
    ref['month'] = ref.period_start.str[:7]
    recipe = ref.drop_duplicates(['topic_id', 'country_iso2']).set_index(['topic_id', 'country_iso2'])
    months = pd.period_range(FIRST_MONTH, as_of, freq='M').astype(str).tolist()

    ok, excluded = [], []
    for (topic, market), g in snap.groupby(['topic_id', 'country_iso2'], sort=True):
        if (topic, market) not in recipe.index:
            excluded.append({'topic_id': topic, 'country_iso2': market, 'reason': 'SERIE_ABSENTE_DU_GT150'})
            continue
        g = g.sort_values('period_start')
        if g.normalization_scope.nunique() != 1:
            reason = 'NORMALISATION_MULTIPLE'
        elif g.period_start.tolist() != months:
            reason = 'FENETRE_NON_CONTINUE_OU_INCOMPLETE'
        elif not g.value.between(0, 100).all() or g.value.max() <= 0:
            reason = 'VALEURS_INVALIDES_OU_NULLES'
        else:
            old = ref[(ref.topic_id == topic) & (ref.country_iso2 == market)].set_index('month').value
            new = g.set_index('period_start').value
            both = pd.concat([old, new], axis=1, join='inner').dropna()
            corr = both.iloc[:, 0].corr(both.iloc[:, 1]) if len(both) >= 24 else float('nan')
            if not corr == corr:          # NaN : série constante ou trop courte
                reason = 'COHERENCE_NON_MESURABLE'
            elif corr < MIN_CORR:
                reason = f'INCOHERENT_AVEC_GT150 (r={corr:.2f})'
            else:
                ok.append((topic, market, round(float(corr), 4), g))
                continue
        excluded.append({'topic_id': topic, 'country_iso2': market, 'reason': reason})
    expected = len(recipe)
    missing = [{'topic_id': t, 'country_iso2': c, 'reason': 'NON_COLLECTEE'}
               for t, c in recipe.index if not ((snap.topic_id == t) & (snap.country_iso2 == c)).any()]
    share = len(ok) / expected
    report['checks'] = {'series_expected': expected, 'series_compatible': len(ok),
                        'share_compatible': round(share, 4), 'min_share': MIN_SERIES_SHARE,
                        'min_corr_vs_frozen': MIN_CORR,
                        'corr_median': float(pd.Series([c for _, _, c, _ in ok]).median()) if ok else None}
    report['excluded_series'] = excluded + missing
    if share < MIN_SERIES_SHARE:
        report.update(status='REJECTED_INCOMPATIBLE',
                      reason=f'{len(ok)}/{expected} séries compatibles (< {MIN_SERIES_SHARE:.0%})')
        return report

    rows = []
    for topic, market, _, g in ok:
        r = recipe.loc[(topic, market)]
        rows.append(pd.DataFrame({
            'topic_id': topic, 'country_iso2': market, 'period_start': g.period_start + '-01',
            'value': g.value.round(4), 'normalization_scope_id': g.normalization_scope,
            'source': 'google_trends_auto_' + g.provider, 'source_url': g.source_url,
            'query_original': r.query_original, 'batch_id': 'AUTO_' + snapshot_sha[:12],
            'is_synthetic': False, 'data_status': DATA_STATUS}))
    out = pd.concat(rows, ignore_index=True)[COLUMNS]
    target_dir = releases_dir() / as_of
    target_dir.mkdir(parents=True, exist_ok=True)
    data_file = target_dir / 'gt_series.csv'
    tmp = data_file.with_suffix('.tmp')
    out.to_csv(tmp, index=False, encoding='utf-8-sig')
    tmp.replace(data_file)
    report.update(status='PUBLISHED', file=data_file.name, sha256=sha256(data_file),
                  rows=len(out), frozen_reference_sha256=sha256(frozen),
                  note='Données d’entrée nouvelles ; modèles gelés inchangés. Indices relatifs, pas des ventes.')
    man = target_dir / 'release.json'
    tmp = man.with_suffix('.tmp')
    tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(man)
    return report
