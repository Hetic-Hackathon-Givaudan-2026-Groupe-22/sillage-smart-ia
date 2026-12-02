"""Ingestion documentaire locale : JSONL, CSV, PDF/TXT/MD avec métadonnées.
Aucun scraping et aucun téléchargement. Une source sans provenance ou droits n'est pas indexée.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, re
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

ALLOWED_RIGHTS = {'internal_use_approved', 'public_reuse_approved'}
MAX_FILE_SIZE_MB = 30


def as_list(v):
    if isinstance(v,list): return [str(x).strip() for x in v if str(x).strip()]
    if not v: return []
    if isinstance(v,str):
        try:
            j=json.loads(v)
            if isinstance(j,list):return as_list(j)
        except (json.JSONDecodeError,TypeError):pass
        return [s.strip() for s in re.split(r'[;,|]',v) if s.strip()]
    raise ValueError('topic_ids / markets must be arrays or ; separated text')


def valid_date(v, field):
    try: date.fromisoformat(str(v))
    except (ValueError,TypeError): raise ValueError(f'{field} must be YYYY-MM-DD')
    return str(v)


def valid_url(s):
    u=urlparse(str(s))
    if u.scheme not in ('http','https') or not u.hostname or u.username or u.password:
        raise ValueError('source_url must be an HTTP(S) URL with hostname')
    return str(s)


def clean_metadata(row):
    required=['doc_id','title','published_at','available_at','source_url','rights_status','source_type']
    if not isinstance(row,dict):raise ValueError('record must be JSON object')
    for key in required:
        if not str(row.get(key,'')).strip():raise ValueError(f'missing {key}')
    if row['rights_status'] not in ALLOWED_RIGHTS:raise ValueError('rights_status not approved')
    record={k:str(row[k]).strip() for k in required}
    record['published_at']=valid_date(record['published_at'],'published_at')
    record['available_at']=valid_date(record['available_at'],'available_at')
    valid_url(record['source_url'])
    if record['available_at'] < record['published_at']:raise ValueError('available_at before published_at')
    record['topic_ids']=as_list(row.get('topic_ids'))
    record['markets']=[x.upper() for x in as_list(row.get('markets'))]
    if any(not re.fullmatch(r'[A-Z]{2}',x) for x in record['markets']):raise ValueError('Invalid market')
    return record


def chunk_text(text, max_chars=1100, overlap=140):
    text=' '.join((text or '').split())
    if len(text)<30:return []
    out=[]; start=0
    while start < len(text):
        end=min(start+max_chars,len(text))
        if end<len(text):
            punct=max(text.rfind('. ',start+int(max_chars*.65),end),text.rfind(' ',start+int(max_chars*.65),end))
            if punct>start:end=punct+1
        frag=text[start:end].strip()
        if len(frag)>=30:out.append(frag)
        if end==len(text):break
        start=max(start+1,end-overlap)
    return out


def records_for_file(path:Path):
    if path.suffix.lower()=='.jsonl':
        for n,line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(),1):
            if line.strip():
                try:record=json.loads(line)
                except json.JSONDecodeError as e:raise ValueError(f'line {n}: {e}')
                yield record,None
    elif path.suffix.lower()=='.csv':
        with path.open(encoding='utf-8-sig',newline='') as f:
            for row in csv.DictReader(f):yield row,None
    elif path.suffix.lower() in ('.pdf','.txt','.md'):
        meta_path=path.with_name(path.name+'.meta.json')
        if not meta_path.is_file():raise ValueError('missing sidecar '+meta_path.name)
        metadata=json.loads(meta_path.read_text(encoding='utf-8'))
        if path.suffix.lower()=='.pdf':
            import fitz
            pdf=fitz.open(path)
            if len(pdf)>500:raise ValueError('PDF too long')
            for idx,page in enumerate(pdf):
                txt=page.get_text('text')
                if txt.strip():yield {**metadata,'content':txt},idx+1
        else:
            yield {**metadata,'content':path.read_text(encoding='utf-8-sig')},None
    else: raise ValueError('unsupported file extension')


def ingest_dir(src:Path,dst:Path):
    if not src.is_dir():raise ValueError(f'missing input directory {src}')
    chunks=[]; errors=[]; seen_ids=set(); n_sources=0
    for path in sorted(src.rglob('*')):
        if not path.is_file() or path.suffix.lower() not in ('.csv','.jsonl','.pdf','.txt','.md'):continue
        if path.name.endswith('.meta.json'):continue
        if path.stat().st_size>MAX_FILE_SIZE_MB*1024*1024:
            errors.append(f'{path.name}: above file size limit');continue
        try:
            per_source=[]
            for row,page in records_for_file(path):
                meta=clean_metadata(row)
                content=row.get('content','')
                if not isinstance(content,str) or len(content.strip())<30:raise ValueError('content too short or missing')
                for i,chunk in enumerate(chunk_text(content)):
                    unique_key=(meta['doc_id'],page,i)
                    if unique_key in seen_ids:raise ValueError('duplicate doc_id/page/segment')
                    seen_ids.add(unique_key)
                    uid=hashlib.sha256(f"{meta['doc_id']}::{page}::{i}::{chunk}".encode()).hexdigest()[:20]
                    per_source.append({**meta,'page':page,'chunk_id':uid,'text':chunk})
            if not per_source:raise ValueError('no text chunks; PDF may be scanned or empty')
            chunks.extend(per_source);n_sources+=1
        except Exception as e:
            errors.append(f'{path.relative_to(src)}: {type(e).__name__}: {e}')
    dst.parent.mkdir(parents=True,exist_ok=True)
    tmp=dst.with_suffix('.tmp')
    tmp.write_text(''.join(json.dumps(x,ensure_ascii=False,sort_keys=True)+'\n' for x in chunks),encoding='utf-8')
    tmp.replace(dst)
    blob=dst.read_bytes()
    manifest={'status':'INDEX_BUILT' if chunks else 'EMPTY_INDEX','n_sources':n_sources,
        'n_chunks':len(chunks),'errors':errors,'sha256':hashlib.sha256(blob).hexdigest(),
        'index_path':str(dst),'rights_restricted_to':sorted(ALLOWED_RIGHTS),
        'note':'Document dates / licenses supplied by data owners; URLs syntactically checked only.'}
    dst.with_suffix('.manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    return manifest


def main():
    p=argparse.ArgumentParser(description='SILLAGE M5 : local document ingestion (no scraping)')
    p.add_argument('--input',type=Path,default=Path('agent3_m5/data/raw'))
    p.add_argument('--out',type=Path,default=Path('agent3_m5/data/index.jsonl'))
    args=p.parse_args()
    print(json.dumps(ingest_dir(args.input,args.out),indent=2,ensure_ascii=False))

if __name__=='__main__':main()
