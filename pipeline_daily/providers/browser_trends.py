"""Experimental public Explore CSV acquisition; only original GT150 recipes.
Requires explicit authorization to automate exports. Never trains or edits GT150."""
import argparse
import csv
import hashlib
import json
import math
import os
import re
import time
from datetime import date
from pathlib import Path
from .serpapi_trends import (recipes_from_frozen, google_trends_url, last_complete_month,
                            _month_end, FIELDS, FIRST_MONTH, ProviderUnavailable)

def months_until(end):
    y,m=map(int,FIRST_MONTH.split("-"))
    while f"{y:04d}-{m:02d}" <= end:
        yield f"{y:04d}-{m:02d}"
        y,m=(y+1,1) if m==12 else (y,m+1)

def parse_csv(path, recipe, end):
    with path.open(encoding="utf-8-sig",newline="") as f:
        rows=list(csv.reader(f))
    idx=next((i for i,row in enumerate(rows) if row and row[0].strip().lower()=="month"),None)
    if idx is None:
        raise ValueError("Expected monthly CSV, not weekly or daily")
    headers=rows[idx][1:]
    if len(headers)!=len(recipe.terms):
        raise ValueError("Unexpected term count")
    for h,t in zip(headers,recipe.terms):
        if h.strip().casefold()!=t.casefold() and not h.strip().casefold().startswith(t.casefold()+":"):
            raise ValueError(f"Unexpected term header: {h!r}, expected {t!r}")
    expected=list(months_until(end))
    data={}
    for row in rows[idx+1:]:
        if not row or not any(row): continue
        if len(row)!=len(headers)+1 or not re.fullmatch(r"\d{4}-\d{2}",row[0]):
            raise ValueError("Invalid monthly row")
        if row[0] in data: raise ValueError("Duplicate month")
        vals=[0.0 if v.strip()=="<1" else float(v) for v in row[1:]]
        if not all(math.isfinite(v) and 0<=v<=100 for v in vals):
            raise ValueError("Invalid index")
        data[row[0]]=vals
    if sorted(data)!=expected:
        raise ValueError("Incomplete or unexpected monthly window")
    return data

def download(page, recipe, end, path):
    url=google_trends_url(recipe,end)+"&hl=en-US"
    response=page.goto(url,wait_until="domcontentloaded",timeout=45000)
    if response and response.status>=400:
        raise RuntimeError(f"HTTP {response.status}")
    # Locate the actual Interest over time widget, not a regional/related-query export.
    heading=page.get_by_text("Interest over time",exact=True).first
    heading.wait_for(state="visible",timeout=30000)
    widget=heading.locator("xpath=ancestor::*[.//button[contains(@aria-label,'Download') or contains(@title,'Download')]][1]")
    button=widget.get_by_role("button",name=re.compile("download",re.I))
    if button.count()!=1:
        raise RuntimeError("Interest over time download button not uniquely identified")
    with page.expect_download(timeout=30000) as event:
        button.click(timeout=15000)
    event.value.save_as(path)

def fetch_snapshot(gt_csv, inbox, today=None, *, limit=None, headed=False, pause_s=10):
    if os.getenv("SILLAGE_BROWSER_EXPORT_AUTHORIZED")!="1":
        raise ProviderUnavailable("Browser export not authorized; set SILLAGE_BROWSER_EXPORT_AUTHORIZED=1 only if permitted")
    from playwright.sync_api import sync_playwright
    today=today or date.today()
    month=last_complete_month(today)
    end=_month_end(month)
    recipes=recipes_from_frozen(gt_csv)
    cache=inbox.parent/"explore_exports"/month
    cache.mkdir(parents=True,exist_ok=True)
    selected=recipes if limit is None else recipes[:limit]
    rows=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=not headed)
        context=browser.new_context(locale="en-US",accept_downloads=True)
        page=context.new_page()
        for i,r in enumerate(selected):
            url=google_trends_url(r,end)
            digest=hashlib.sha256(url.encode()).hexdigest()
            path=cache/(digest+".csv")
            try:
                if not path.exists():
                    tmp=cache/(digest+".part")
                    download(page,r,end,tmp)
                    parse_csv(tmp,r,month)
                    tmp.replace(path)
                    time.sleep(pause_s)
                data=parse_csv(path,r,month)
            except Exception as exc:
                try: page.screenshot(path=str(cache/(digest+"_debug.png")))
                except Exception: pass
                raise ProviderUnavailable(f"Explore recipe {i+1}/{len(selected)} {r.geo}: {exc}") from exc
            print(f"Explore {i+1}/{len(selected)} {r.geo}: {len(data)} months",flush=True)
            for topic,term in r.series:
                for m,vals in sorted(data.items()):
                    rows.append(dict(topic_id=topic,country_iso2=r.geo,period_start=m,
                        value=vals[r.terms.index(term)],normalization_scope="gt_browser_"+digest[:16],
                        source_url=url,collected_at=today.isoformat(),provider="internal_export",is_synthetic="false"))
        browser.close()
    if limit is not None:
        return dict(status="PROBE_ONLY",recipes=len(selected),observations=len(rows),cache=str(cache))
    inbox.mkdir(parents=True,exist_ok=True)
    target=inbox/f"gt_browser_{month}_{today.isoformat()}.csv"
    tmp=target.with_suffix(".part")
    with tmp.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=FIELDS);w.writeheader();w.writerows(rows)
    tmp.replace(target)
    return dict(status="FETCHED",file=target.name,requests=len(selected),observations=len(rows),last_complete_month=month,provider="google_trends_browser")

if __name__=="__main__":
    from pipeline_daily.releases import frozen_gt
    p=argparse.ArgumentParser()
    p.add_argument("--probe",type=int,default=1)
    p.add_argument("--headed",action="store_true")
    a=p.parse_args()
    if a.probe<1: p.error("--probe must be positive")
    print(json.dumps(fetch_snapshot(frozen_gt(),Path(os.getenv("SILLAGE_PIPELINE_DATA","pipeline_daily/data"))/"inbox",limit=a.probe,headed=a.headed),indent=2))
