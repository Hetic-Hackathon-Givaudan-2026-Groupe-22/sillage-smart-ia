"""Contexte Google Trends réel, en lecture seule."""
import csv
from collections import defaultdict
from pathlib import Path

GT = Path(__file__).resolve().parents[1] / (
    "M2/data/collecte_gt150/"
    "GT150_TECH_20261201T115640Z/csv/"
    "02_M3_M4_SERIES_94MOIS_TECH_PASS.csv"
)

def _source(as_of_month):
    """Dernière donnée validée disponible à la date as_of (GT150 gelé ou release automatique)."""
    from pipeline_daily import releases
    usable = [m for m in releases.available() if m <= as_of_month]
    month = usable[-1] if usable else releases.FROZEN_AS_OF
    if month <= releases.FROZEN_AS_OF:
        return GT, "GT150_REAL"
    return releases.resolve(month)["path"], f"GT_AUTO_RELEASE_{month}"


def get_gt_context(topic_id, markets=None, as_of_month="2026-10"):
    markets = {m.upper() for m in (markets or [])}
    groups = defaultdict(list)
    path, source = _source(as_of_month)

    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if row["topic_id"] != topic_id:
                continue
            market = row["country_iso2"].upper()
            if markets and market not in markets:
                continue
            month = row["period_start"][:7]
            if month > as_of_month:
                continue
            if row["is_synthetic"].lower() != "false":
                continue

            try:
                value = float(row["value"])
            except (ValueError, TypeError):
                continue

            groups[(market, row["normalization_scope_id"])].append(
                (month, value)
            )

    result = []
    for (market, scope), observations in sorted(groups.items()):
        observations.sort()
        result.append({
            "country_iso2": market,
            "normalization_scope_id": scope,
            "observations": len(observations),
            "first_month": observations[0][0],
            "last_month": observations[-1][0],
            "last_index": observations[-1][1],
            "last_6_months": [
                {"month": m, "index": v}
                for m, v in observations[-6:]
            ],
            "data_type": "GOOGLE_TRENDS_OBSERVED_INDEX",
            "business_validation": "TECHNICAL_PASS_ONLY",
            "warning": (
                "Indice relatif, pas des ventes. "
                "Ne pas comparer les niveaux entre "
                "normalization_scope_id différents."
            ),
        })

    return {
        "topic_id": topic_id,
        "as_of_month": as_of_month,
        "source": source,
        "series": result,
        "status": "DATA_FOUND" if result else "NO_MATCH",
    }
