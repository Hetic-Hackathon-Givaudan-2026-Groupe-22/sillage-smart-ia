"""Experimental Google Trends Food & Drink CSV export via public browser UI."""
import argparse
import csv
import datetime as dt
import json
import re
import sqlite3
from pathlib import Path
from sillage_food_rss import MARKETS, GT_CSV, load_catalog, matches

def read_export(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames or []
        key = next((x for x in fields if x.strip().casefold() in
                    ("trends", "trend", "search query", "search queries")), None)
        if key is None:
            raise ValueError(f"Unrecognized CSV headers: {fields}")
        return [(row[key].strip(), row) for row in reader if row.get(key, "").strip()]

def collect(page, market, output):
    url = f"https://trends.google.com/trending?geo={market}&hours=168&category=5&hl=en-US"
    response = page.goto(url, wait_until="domcontentloaded", timeout=45000)
    if response and response.status >= 400:
        raise RuntimeError(f"HTTP {response.status}")
    # Fail closed if the visible category is not confirmed.
    category = page.get_by_text(re.compile(r"^Food\s*(?:&|and)\s*Drink$", re.I))
    category.first.wait_for(state="visible", timeout=20000)
    export = page.get_by_role("button", name=re.compile("export", re.I))
    # Keep the export menu below the fixed Google navigation bar.
    page.evaluate("window.scrollTo(0, 0)")
    export.first.click(timeout=15000)
    # Match the actual menu action, never the decorative "csv" icon.
    action = page.get_by_role("menuitem", name=re.compile(r"CSV", re.I))
    if not action.count():
        action = page.get_by_text(re.compile(r"^(?:Download|Export)\s+(?:as\s+)?CSV(?:\s+file)?$", re.I))
    action.first.wait_for(state="visible", timeout=10000)
    with page.expect_download(timeout=30000) as download:
        # Keyboard activation avoids the sticky header intercepting pointer events.
        action.first.press("Enter", timeout=10000)
    download.value.save_as(output)
    return url

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--markets", nargs="+", choices=MARKETS, default=list(MARKETS))
    p.add_argument("--headed", action="store_true")
    p.add_argument("--output", type=Path, default=Path("pipeline_daily/data/food_browser"))
    args = p.parse_args()
    from playwright.sync_api import sync_playwright
    catalog = load_catalog(GT_CSV)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = args.output / stamp
    output.mkdir(parents=True, exist_ok=True)
    summary = {}
    with sqlite3.connect(args.output / "candidates.sqlite") as db:
        db.execute("""CREATE TABLE IF NOT EXISTS food_candidates (
            market TEXT, title TEXT, observed_at TEXT, payload TEXT,
            PRIMARY KEY(market,title,observed_at))""")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=not args.headed)
            context = browser.new_context(locale="en-US", accept_downloads=True)
            for market in args.markets:
                page = context.new_page()
                try:
                    path = output / f"{market}.csv"
                    url = collect(page, market, path)
                    rows = read_export(path)
                    known = 0
                    for title, row in rows:
                        tags = matches(title, catalog[market])
                        known += bool(tags)
                        payload = {"title":title,"market":market,"source_url":url,
                                   "category":"Food & Drink","matched_terms":tags,
                                   "source_fields":row,"status":"CANDIDATE_UNVALIDATED"}
                        db.execute("INSERT OR IGNORE INTO food_candidates VALUES (?,?,?,?)",
                                   (market,title,stamp,json.dumps(payload,ensure_ascii=False)))
                    db.commit()
                    summary[market] = {"status":"OK" if rows else "EMPTY_EXPORT",
                                       "items":len(rows),"known":known,"unmatched":len(rows)-known,
                                       "csv":str(path)}
                except Exception as exc:
                    db.rollback()
                    summary[market] = {"status":"ERROR","error":str(exc)}
                    try:
                        page.screenshot(path=str(output / f"{market}_debug.png"))
                    except Exception:
                        pass
                finally:
                    page.close()
            browser.close()
    print(json.dumps(summary,ensure_ascii=True,indent=2))
    return 0 if all(x["status"]=="OK" for x in summary.values()) else 1

if __name__ == "__main__":
    raise SystemExit(main())
