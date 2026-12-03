"""Independent, best-effort food RSS watch. No model or GT150 writes."""
import argparse
import csv
import unicodedata
import datetime as dt
import json
import re
import sqlite3
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

MARKETS = ("FR", "US", "JP", "KR", "AE")
# Conservative seed lexicon; extend after human review.
TERMS = (
    "matcha", "pistachio", "pistache", "yuzu", "chocolat", "chocolate",
    "mochi", "kombucha", "bubble tea", "caramel", "vanille", "vanilla",
    "umami", "ramen", "kimchi", "tiramisu", "croissant", "baklava",
    "抹茶", "ピスタチオ", "柚子", "チョコレート", "餅", "ラーメン",
    "말차", "피스타치오", "초콜릿", "김치", "라멘",
    "ماتشا", "فستق", "شوكولاتة", "كنافة", "كراميل",
)
NS = {"ht": "https://trends.google.com/trending/rss"}
ROOT = Path(__file__).resolve().parent
GT_CSV = ROOT / "M2/data/collecte_gt150/GT150_TECH_20261201T115640Z/csv/02_M3_M4_SERIES_94MOIS_TECH_PASS.csv"

def normalize(value):
    return unicodedata.normalize("NFKC", value).casefold().strip()

def load_catalog(path):
    terms = {market: set(TERMS) for market in MARKETS}
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not {"country_iso2", "query_original"}.issubset(reader.fieldnames or []):
            raise ValueError("GT150 missing required columns")
        for row in reader:
            market = row["country_iso2"].upper()
            term = normalize(row["query_original"])
            if market in terms and len(term) >= 2 and not term.startswith("/"):
                terms[market].add(term)
    return {market: tuple(sorted(values)) for market, values in terms.items()}

def matches(title, terms=TERMS):
    title = normalize(title)
    return [t for t in terms if (t in title if any("\u3040" <= c <= "\u9fff" for c in t)
            else re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", title))]

def parse(payload, market, terms=TERMS):
    root = ET.fromstring(payload)
    if root.tag != "rss" or root.find("channel") is None:
        raise ValueError("Unexpected RSS format")
    for item in root.findall("./channel/item"):
        title = item.findtext("title", "").strip()
        tags = matches(title, terms)
        if tags:
            yield {"market": market, "title": title, "terms": tags,
                   "published": item.findtext("pubDate", ""),
                   "link": item.findtext("link", ""),
                   "traffic": item.findtext("ht:approx_traffic", "", NS),
                   "status": "CANDIDATE_UNVALIDATED"}

def run(db, catalog):
    db.parent.mkdir(parents=True, exist_ok=True)
    summary = {}
    with sqlite3.connect(db) as con:
        con.execute("""CREATE TABLE IF NOT EXISTS candidates (
            market TEXT, title TEXT, published TEXT, payload TEXT,
            first_seen TEXT, PRIMARY KEY(market,title,published))""")
        for market in MARKETS:
            try:
                url = "https://trends.google.com/trending/rss?geo=" + market
                req = urllib.request.Request(url, headers={"User-Agent": "SILLAGE-FoodWatch/1.0"})
                with urllib.request.urlopen(req, timeout=20) as response:
                    data = response.read(2_000_001)
                if len(data) > 2_000_000:
                    raise ValueError("RSS too large")
                items = ET.fromstring(data).findall('./channel/item')
                rows = list(parse(data, market, catalog[market]))
                before = con.total_changes
                for row in rows:
                    con.execute("INSERT OR IGNORE INTO candidates VALUES (?,?,?,?,?)",
                                (market,row["title"],row["published"],
                                 json.dumps(row,ensure_ascii=False),
                                 dt.datetime.now(dt.timezone.utc).isoformat()))
                con.commit()
                summary[market] = {"status":"OK" if items else "EMPTY_FEED","items":len(items),
                                   "lexicon_size":len(catalog[market]),"matches":len(rows),
                                   "new":con.total_changes-before}
            except Exception as exc:
                con.rollback()
                summary[market] = {"status":"ERROR","error":str(exc)}
    return summary

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, default=Path("pipeline_daily/data/food_rss/candidates.sqlite"))
    p.add_argument('--catalog', type=Path, default=GT_CSV)
    args = p.parse_args()
    result = run(args.db, load_catalog(args.catalog))
    print(json.dumps(result,ensure_ascii=True,indent=2))
    raise SystemExit(0 if all(x["status"]=="OK" for x in result.values()) else 1)
