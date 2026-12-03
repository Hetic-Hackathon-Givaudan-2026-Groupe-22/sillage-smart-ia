"""Single scheduled entry point: discovery + existing validated M1-M5 cycle."""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from sillage_daily_cycle import data_dir

ROOT = Path(__file__).resolve().parent

def run_step(args, timeout):
    try:
        p = subprocess.run([sys.executable, "-X", "utf8", *args],
                           cwd=ROOT, timeout=timeout, check=False)
        return {"status": "OK" if p.returncode == 0 else "FAILED",
                "exit_code": p.returncode}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"status": "FAILED", "error": str(exc)}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--skip-discovery", action="store_true")
    parser.add_argument("--provider", choices=["none", "auto", "browser"], default="none")
    args = parser.parse_args()
    base = data_dir()
    started = datetime.now(timezone.utc).isoformat()
    discovery = {"status": "SKIPPED"}
    if not args.skip_discovery:
        if os.getenv("SILLAGE_BROWSER_EXPORT_AUTHORIZED") != "1":
            discovery = {"status": "SKIPPED_NOT_AUTHORIZED"}
        else:
            discovery = run_step(["sillage_food_browser.py", "--output",
                str(base / "food_browser")] + (["--headed"] if args.headed else []), 900)
    cycle = run_step(["sillage_daily_cycle.py", "--provider", args.provider], 5400)
    # Discovery is never substituted for historical observations.
    status = "SUCCESS" if discovery["status"] in ("OK","SKIPPED") and cycle["status"] == "OK" else "PARTIAL_OR_FAILED"
    report = {"status":status,"started_utc":started,
              "finished_utc":datetime.now(timezone.utc).isoformat(),
              "discovery":discovery,"cycle":cycle,"provider":args.provider,
              "retrain_models":False}
    base.mkdir(parents=True,exist_ok=True)
    target=base/"last_automation.json"
    tmp=target.with_suffix(".tmp")
    tmp.write_text(json.dumps(report,indent=2),encoding="utf-8")
    tmp.replace(target)
    print(json.dumps(report,indent=2))
    return 0 if status=="SUCCESS" else 2

if __name__=="__main__":
    raise SystemExit(main())
