#!/usr/bin/env python3
"""SILLAGE M5 — audit read-only des vraies collectes OFF/CAA.

Python 3.12 stdlib; aucun accès réseau, aucune modification des fichiers originaux,
aucune génération de métadonnées ou de droits. Résultats: inventaire, colonnes,
synthèses QA, alertes et pistes de mapping. Les valeurs personnelles ne sont pas copiées.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

SUFFIXES = {'.csv', '.json', '.jsonl', '.ndjson', '.xlsx', '.xls', '.parquet', '.pdf', '.txt', '.tsv'}
MAX_SAMPLE_BYTES = 25 * 1024 * 1024
MAX_FILES = 4000

FIELDS = {
    'date': ('date', 'published', 'publication', 'available', 'created', 'creation', 'updated', 'modified', 'first_seen', 'timestamp', 'year', '年月', '届出日'),
    'url': ('url', 'link', 'uri', 'website', 'permalink', 'webpage', 'href', 'source_url'),
    'identity': ('doc_id', 'source_id', 'record_id', 'code', 'barcode', 'gtin', 'ean', 'id', '届出番号'),
    'label': ('title', 'name', 'product', 'nom', 'food', 'aliment', 'ingredient', 'category', 'brand', '商品名', '食品名'),
    'country': ('country', 'market', 'region', 'geo', 'countries', 'pays', '国'),
    'content': ('text', 'description', 'content', 'ingredients', 'summary', 'details', 'explanation', 'reason', '原材料', '説明'),
    'rights': ('license', 'licence', 'rights', 'copyright', 'terms', 'attribution'),
    'quality': ('quality', 'qa', 'status', 'confidence', 'flag', 'source_type', 'provenance'),
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def describe_fields(names: list[str]) -> dict:
    return {k: [n for n in names if any(token in str(n).casefold() for token in vals)]
            for k, vals in FIELDS.items()}


def table_metadata(path: Path) -> dict:
    with path.open('r', newline='', encoding='utf-8-sig', errors='replace') as f:
        sample = f.read(8192)
        f.seek(0)
        try: dialect = csv.Sniffer().sniff(sample, delimiters=',;\t|')
        except csv.Error: dialect = csv.excel
        reader = csv.reader(f, dialect)
        names = next(reader, [])
        # Sample only for a quick audit: counts are lower bounds if we stop early.
        rows = 0
        for _ in reader:
            rows += 1
            if rows >= 2000: break
    return {'columns': names, 'sampled_rows': rows,
            'row_count_is_at_least': rows, 'sample_truncated': rows >= 2000,
            'candidate_columns': describe_fields(names)}


def json_metadata(path: Path) -> dict:
    if path.suffix.lower() in {'.jsonl', '.ndjson'}:
        with path.open(encoding='utf-8-sig', errors='replace') as f:
            objects = []
            for line in f:
                if line.strip():
                    try: objects.append(json.loads(line))
                    except json.JSONDecodeError: break
                if len(objects) >= 20: break
        names = sorted({str(k) for d in objects if isinstance(d, dict) for k in d})
        return {'columns': names, 'sampled_json_lines': len(objects), 'candidate_columns': describe_fields(names)}
    obj = json.loads(path.read_text(encoding='utf-8-sig', errors='replace'))
    if isinstance(obj, dict):
        names = list(obj.keys())
        result = {'columns': names, 'json_kind':'object', 'candidate_columns': describe_fields(names)}
        # QA summaries: report primitive aggregate values, never document excerpts.
        if any(s in path.name.casefold() for s in ('qa', 'quality', 'manifest', 'summary')):
            result['qa_aggregates'] = {str(k):v for k,v in obj.items()
                if isinstance(v,(int,float,bool)) and len(str(k))<=100}
        return result
    if isinstance(obj, list):
        names = sorted({str(k) for d in obj[:20] if isinstance(d, dict) for k in d})
        return {'columns': names, 'json_kind':'array','array_length':len(obj),
                'candidate_columns': describe_fields(names)}
    return {'json_kind':type(obj).__name__}


def discover(base: Path, off: Path | None, caa: Path | None, extra: Path | None):
    paths = {
        'OFF_BULK': off or (base / 'SILLAGE_OFF_BULK_V2' / 'output'),
        'CAA_JP': caa or (base / 'SILLAGE_LOCAL_MARKETS_V1' / 'output' / 'japan_caa'),
    }
    if extra: paths['ADDITIONAL_LOCAL_DATA'] = extra
    return paths


def run(args):
    roots=discover(args.base, args.off, args.caa, args.extra)
    out=args.out
    if out.exists():raise ValueError(f'Le dossier de sortie existe déjà : {out}. Choisir --out différent, aucun écrasement.')
    out.mkdir(parents=True)
    records=[]; errors=[]; total_files=0
    for category, root in roots.items():
        if not root.is_dir():
            errors.append(f'{category}: dossier introuvable — {root}')
            continue
        for p in sorted(root.rglob('*')):
            if not p.is_file() or p.suffix.lower() not in SUFFIXES:continue
            total_files += 1
            if total_files>MAX_FILES:
                errors.append(f'Limite de sécurité: {MAX_FILES} fichiers atteinte')
                break
            base_record={'collection':category, 'path':str(p.resolve()),
                'relative_path':str(p.relative_to(root)),
                'type':p.suffix.lower(), 'size_bytes':p.stat().st_size,
                'sha256':sha256(p), 'fields':[], 'candidate_columns':{}, 'status':'OK'}
            try:
                if p.suffix.lower() in {'.csv','.tsv'} and p.stat().st_size<=MAX_SAMPLE_BYTES:
                    meta=table_metadata(p)
                elif p.suffix.lower() in {'.json','.jsonl','.ndjson'} and p.stat().st_size<=MAX_SAMPLE_BYTES:
                    meta=json_metadata(p)
                else:
                    meta={'note':'Too large or binary format: columns not read; original SHA recorded'}
                base_record.update(meta)
            except Exception as e:
                base_record['status']='SCHEMA_READ_ERROR'
                base_record['error']=f'{type(e).__name__}: {e}'
                errors.append(f'{category}/{p.name}: {type(e).__name__}: {e}')
            records.append(base_record)
    overview={k:{'root':str(v),'exists':v.is_dir(),
        'n_files':sum(r['collection']==k for r in records)} for k,v in roots.items()}
    audit={'status':'REAL_SOURCE_INVENTORY_ONLY_NO_RAG_INDEX', 'generated_at_utc':datetime.now(timezone.utc).isoformat(),
       'roots':overview, 'n_files':len(records), 'source_files':records,
       'errors':errors, 'no_document_body_exported':True,
       'rights_not_automatically_approved':True,
       'published_at_not_inferred_from_export_date':True,
       'next_step':'review source mapping/dates/rights, then convert to canonical M5 JSONL'}
    (out/'inventory.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8')
    with (out/'columns.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f);w.writerow(['collection','file','size_bytes','sampled_rows_or_array_length','status','columns','date_candidates','url_candidates','id_candidates','title_candidates','country_candidates','content_candidates','rights_candidates'])
        for row in records:
            cc=row.get('candidate_columns') or {}
            w.writerow([row['collection'],row['relative_path'],row['size_bytes'],
                row.get('sampled_rows',row.get('array_length','')),
                row['status'],';'.join(row.get('columns',[])),
                ';'.join(cc.get('date',[])), ';'.join(cc.get('url',[])),
                ';'.join(cc.get('identity',[])), ';'.join(cc.get('label',[])),
                ';'.join(cc.get('country',[])), ';'.join(cc.get('content',[])),
                ';'.join(cc.get('rights',[]))])
    summary_lines=['# Audit OFF / CAA — SILLAGE M5','',
        '**Audit en lecture seule : aucune donnée documentaire n’a été indexée ni modifiée.**','']
    for key,v in overview.items():
        summary_lines.append(f"- {key}: {'TROUVÉ' if v['exists'] else 'ABSENT'} — {v['n_files']} fichiers — `{v['root']}`")
    summary_lines += ['', f'- Total : **{len(records)}** fichiers retenus', f'- Erreurs de lecture : **{len(errors)}**', '',
        '## Pour indexer ensuite',
        '1. Lire `columns.csv` pour identifier les véritables champs OFF/CAA.',
        '2. Documenter les sources URL et les droits, sans présumer que toutes les données CAA sont réutilisables.',
        '3. Utiliser uniquement des dates `published_at`/`available_at` attestées, sans assimiler date d’export à date de publication.',
        '4. Créer un JSONL canonique pour `agent3_m5.ingest` en conservant doc_id, titre, contenu, source, pays, concept et dates.',
        '5. N’indexer que les passages autorisés et sourcés, puis lancer ChromaDB/Qwen.', '',
        '## Données à partager pour poursuivre',
        'Les fichiers `summary.md` et `columns.csv`, et si nécessaire `inventory.json`. Ne pas partager les exports bruts sans vérification de droits.','']
    (out/'summary.md').write_text('\n'.join(summary_lines),encoding='utf-8')
    print(json.dumps({'status':audit['status'],'n_files':len(records),'roots':overview,
            'errors_count':len(errors),'out':str(out)},ensure_ascii=False,indent=2))
    return audit


def main():
    ap=argparse.ArgumentParser(description='Audit read-only OFF/CAA vers M5 — stdlib Python 3.12')
    ap.add_argument('--base',type=Path,default=Path.home()/'Projects'/'Givaudan')
    ap.add_argument('--off',type=Path,default=None)
    ap.add_argument('--caa',type=Path,default=None)
    ap.add_argument('--extra',type=Path,default=None,help='option: autre corpus local')
    ap.add_argument('--out',type=Path,required=True,help='Nouveau dossier de rapport (ne doit pas exister)')
    args=ap.parse_args()
    run(args)
if __name__=='__main__':main()
