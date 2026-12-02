#!/usr/bin/env python3
"""Preflight for team deployment. No training and no TEST23 reading."""
from __future__ import annotations
import argparse,json,sys
from pathlib import Path
if __package__ in ('',None):
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from agent1_release.settings import Settings,GT_SHA,M2_SHA,V1_SHA,V3_SHA
from agent1_release.models_runtime import digest


def audit(cfg:Settings):
    expected={'gt':GT_SHA,'m2_model':M2_SHA,'v1':V1_SHA,'v3':V3_SHA}
    files={}; errors=[]
    try:
        import json as _json
        vm=_json.loads(cfg.v2_manifest.read_text(encoding='utf-8')) if cfg.v2_manifest.is_file() else {}
    except (ValueError,OSError) as exc:
        vm={}
        errors.append('v2_manifest: unreadable or malformed')
    if vm:
        expected['v2']=vm.get('selected_model_weights_sha256')
        expected['v2_logistic']=vm.get('logistic_baseline_portable_json_sha256')
    for key,path in cfg.paths().items():
        exists=path.is_file()
        entry={'exists':exists,'path':str(path)}
        if exists and key in expected:
            entry['sha256']=digest(path)
            entry['sha256_matches_frozen']=bool(expected[key]) and entry['sha256']==expected[key]
            if not entry['sha256_matches_frozen']:errors.append(f'{key}: frozen checksum mismatch')
        if not exists:
            errors.append(f'{key}: missing')
        files[key]=entry
    return {'status':'AGENT1_FULL_RUNTIME_READY' if not errors else 'AGENT1_RUNTIME_INCOMPLETE',
            'checks':files,'errors':errors,'m1_m2_m3_refit':False,
            'test23_uses_predictions_not_labels':True,
            'approval_needed_before_public_exposure':True}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--strict',action='store_true',help='fail on missing model/data, before deploy')
    args=p.parse_args()
    report=audit(Settings.from_env())
    print(json.dumps(report,indent=2,ensure_ascii=False))
    if args.strict and report['errors']:return 2
    return 0

if __name__=='__main__':raise SystemExit(main())
