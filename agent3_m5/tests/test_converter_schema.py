"""Tests unitaires de conversion (fixtures artificielles de code, NON indexees comme donnees reelles)."""
from pathlib import Path
import importlib.util
import csv
import json
from datetime import datetime, timezone
import pytest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'convert_off_caa_real.py'
spec = importlib.util.spec_from_file_location('offcaa_converter_for_tests', SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)


def setup_local(tmp):
    offdir = tmp / 'SILLAGE_OFF_BULK_V2/output/off_bulk_20'
    caadir = tmp / 'SILLAGE_LOCAL_MARKETS_V1/output/japan_caa/run_1'
    offdir.mkdir(parents=True)
    caadir.mkdir(parents=True)
    write_csv(offdir/'off_product_candidates.csv', [
        {'concept_id':'matcha','code':'1234567890123','product_name':'Boisson au thé matcha',
         'brands':'Marque test','countries_tags':'en:france','ingredients_text':'thé vert, eau'},
        {'concept_id':'matcha','code':'1234567890123','product_name':'Boisson au thé matcha',
         'brands':'Marque test','countries_tags':'en:france','ingredients_text':'thé vert, eau'},
    ])
    (offdir/'qa_summary.json').write_text(json.dumps({'source_license':'ODbL','download_collected_at_utc':'2026-11-29T14:00:00Z'}),encoding='utf-8')
    write_csv(caadir/'normalized_candidates.csv', [{
        'notification_id':'JA-0123','notification_date':'2025-01-02',
        'product_name_ja':'抹茶の飲み物', 'food_description_ja':'抹茶を使用した食品',
        'source_url':'https://example.org/caa', 'withdrawn_as_of_export':'true',
        'allowed_use_status':'internal_review', 'planned_sale_start_date':'2025-02-01'}])
    (caadir/'manifest.json').write_text(json.dumps({'source_url':'https://example.org/caa','snapshot_date':'2026-11-30','data_use_status':'internal_review'}),encoding='utf-8')
    return tmp


def test_inspect_no_document_created(tmp_path):
    base=setup_local(tmp_path)
    out=base/'schema.json'
    m=mod.main(['inspect','--base',str(base),'--out',str(out)])
    assert m['status']=='SOURCE_SCHEMA_AUDIT_ONLY_NO_DOCUMENT_CREATED'
    assert 'product_name' in m['schemas']['OFF']['columns']
    assert 'notification_date' in m['schemas']['CAA_JP']['columns']
    assert not list(base.rglob('*.jsonl'))


def test_reject_without_approval(tmp_path):
    base=setup_local(tmp_path)
    with pytest.raises(SystemExit):
        mod.main(['build','--base',str(base),'--out',str(base/'docs.jsonl')])
    assert not (base/'docs.jsonl').exists()


def test_build_canonical_and_ingest(tmp_path):
    base=setup_local(tmp_path)
    out=base/'docs.jsonl'
    m=mod.main(['build','--base',str(base),'--out',str(out),'--approve-internal-use',
                '--approved-by','reviewer-test','--max-off','10','--max-caa','10'])
    docs=[json.loads(line) for line in out.read_text(encoding='utf-8').splitlines()]
    assert m['n_docs']==2
    assert len(docs)==2
    assert len(set(d['doc_id'] for d in docs))==2
    assert all(d['available_at']==datetime.now(timezone.utc).strftime('%Y-%m-%d') for d in docs)
    assert docs[0]['topic_ids']==['matcha'] and docs[0]['markets']==['FR']
    assert docs[1]['topic_ids']==[] and docs[1]['markets']==['JP']
    assert 'PAS date de publication' in docs[1]['content']
    # Integration test with the real M5 ingestion contract in the delivery.
    import sys
    root=Path(__file__).resolve().parents[3]
    if (root/'agent3_m5/ingest.py').exists():
        sys.path.insert(0,str(root))
        from agent3_m5.ingest import ingest_dir
        raw=base/'raw';raw.mkdir()
        (raw/'converted.jsonl').write_bytes(out.read_bytes())
        manifest=ingest_dir(raw,base/'index.jsonl')
        assert manifest['status']=='INDEX_BUILT'
        assert manifest['n_chunks']>=2
        assert not manifest['errors']


def test_off_without_barcode_or_source_is_not_fabricated():
    doc,reason=mod.off_doc({'concept_id':'matcha','product_name':'Produit X'},'2026-12-02')
    assert doc is None and reason=='no_verified_source_identifier_for_url'


def test_no_caa_commercial_sale_conflation():
    doc,reason=mod.caa_doc({'notification_id':'abc','product_name_ja':'食品','source_url':'https://example.org/caa',
                              'notification_date':'2020-06-10','planned_sale_start_date':'2020-07-01'}, {},'2026-12-02')
    assert reason is None
    assert doc['published_at']=='2026-12-02' and doc['available_at']=='2026-12-02'
    assert 'non vérifiée comme lancement effectif' in doc['content']
