"""Private, read-only handoff archive. No keys, no training, no database rebuild."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from agent1_release.settings import Settings
from sillage_daily_cycle import data_dir, latest_cycle

def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):
            h.update(chunk)
    return h.hexdigest()

def inventory():
    files={p.resolve().relative_to(ROOT).as_posix():p for p in Settings.from_env().paths().values()}
    required=["agent_v1/data/operational_m3_v31_18_reels.json",
              "agent3_m5/data/catalog.sqlite3","agent3_m5/data/staging/off_candidates.jsonl",
              "agent3_m5/data/staging/caa_candidates.jsonl","agent3_m5/data/index.jsonl",
              "agent3_m5/data/index.manifest.json","agent3_m5/data/vector_manifest.json",
              "M2/data/collecte_gt150/GT150_TECH_20261201T115640Z/csv/01_ALL_66889_WITH_SOURCE_QA.csv"]
    for rel in required:
        files[rel]=ROOT/rel
    for p in (ROOT/"agent3_m5/data/chroma_db").rglob("*"):
        if p.is_file():files[p.relative_to(ROOT).as_posix()]=p
    base=data_dir()
    cycle=latest_cycle()
    if not cycle or cycle.get("status")!="SUCCESS":
        raise ValueError("No complete successful cycle")
    rid=cycle["run_id"]
    if not re.fullmatch(r"[0-9T Z]+",rid):raise ValueError("Invalid run id")
    for rel in ("cycles/latest.json",f"cycles/{rid}/cycle.json",f"cycles/{rid}/m1_signals_all.csv"):
        files["pipeline_daily/data/"+rel]=base/rel
    for rel in ("food_browser/candidates.sqlite","last_automation.json"):
        if (base/rel).is_file():files["pipeline_daily/data/"+rel]=base/rel
    # Include validated release files and their original immutable snapshot, not inbox/secrets.
    from pipeline_daily import releases
    for month in releases.available():
        if month==releases.FROZEN_AS_OF:continue
        info=releases.resolve(month)
        manifest=releases.releases_dir()/month/"release.json"
        m=json.loads(manifest.read_text(encoding="utf-8"))
        digest=m["snapshot_sha256"]
        if not re.fullmatch(r"[0-9a-f]{64}",digest):raise ValueError("Invalid snapshot hash")
        files[f"pipeline_daily/data/releases/{month}/release.json"]=manifest
        files[f"pipeline_daily/data/releases/{month}/{info['path'].name}"]=info["path"]
        files[f"pipeline_daily/data/archive/{digest}.csv"]=base/"archive"/(digest+".csv")
    missing=[r for r,p in files.items() if not p.is_file()]
    if missing:raise FileNotFoundError(", ".join(missing))
    return files

def pack(out):
    files=inventory()
    if out.exists():raise FileExistsError(out)
    # Exclusive creation; any incomplete output is explicitly marked by missing manifest.
    with ZipFile(out,"x",ZIP_DEFLATED,compresslevel=5,allowZip64=True) as z:
        records=[]
        for rel,p in sorted(files.items()):
            digest=sha(p)
            z.write(p,rel)
            if sha(p)!=digest:raise RuntimeError("Resource changed while packing: "+rel)
            records.append({"path":rel,"bytes":p.stat().st_size,"sha256":digest})
        z.writestr("HANDOFF_MANIFEST.json",json.dumps({"version":1,"private":True,"files":records},indent=2))
    print("HANDOFF_PACK_OK",out,sha(out))

def verify(out):
    with ZipFile(out) as z:
        m=json.loads(z.read("HANDOFF_MANIFEST.json"))
        names=z.namelist()
        records=m["files"]
        if len(names)!=len(set(names)) or set(names)!={r["path"] for r in records}|{"HANDOFF_MANIFEST.json"}:
            raise ValueError("Archive inventory mismatch")
        for r in records:
            p=Path(r["path"])
            if p.is_absolute() or ".." in p.parts or "\\" in r["path"] or ":" in r["path"]:
                raise ValueError("Unsafe member path")
            h=hashlib.sha256();n=0
            with z.open(r["path"]) as f:
                for chunk in iter(lambda:f.read(1024*1024),b""):
                    h.update(chunk);n+=len(chunk)
            if h.hexdigest()!=r["sha256"] or n!=r["bytes"]:raise ValueError("Hash mismatch: "+r["path"])
    print("HANDOFF_VERIFY_OK",len(records),"files")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["pack","verify"])
    p.add_argument("--bundle",type=Path,required=True)
    a=p.parse_args()
    (pack if a.action=="pack" else verify)(a.bundle.resolve())
