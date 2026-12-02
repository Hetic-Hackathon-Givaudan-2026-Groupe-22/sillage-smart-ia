#!/usr/bin/env python3
"""Convertit les vrais exports OFF + CAA japonais en documents canoniques M5.

Modes: inspect (lecture seule et sans extrait de donnees), build (conversion autorisee).
Aucune nouvelle collecte, aucun scraping, aucune traduction inventee. Ne modifie jamais les
sources. Les fiches produites sont des syntheses internes DATEES DE LEUR CREATION, et non
des reproductions antidatees de publications historiques.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

BASE_DEFAULT = Path.home() / "Projects" / "Givaudan"
OFF_REL = Path("SILLAGE_OFF_BULK_V2/output/off_bulk_20/off_product_candidates.csv")
OFF_QA_REL = Path("SILLAGE_OFF_BULK_V2/output/off_bulk_20/qa_summary.json")
CAA_SUBDIR = Path("SILLAGE_LOCAL_MARKETS_V1/output/japan_caa")
MAX_CONTENT = 3500
MAX_FIELDSIZE = 100_000_000
csv.field_size_limit(MAX_FIELDSIZE)


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def as_date(raw) -> str:
    value = str(raw or "").strip()
    m = re.match(r"^(\d{4}-\d{2}-\d{2})", value)
    if not m:
        return ""
    try:
        return datetime.strptime(m.group(1), "%Y-%m-%d").strftime("%Y-%m-%d")
    except ValueError:
        return ""


def is_http(url) -> bool:
    try:
        parsed = urlparse(str(url).strip())
        return parsed.scheme in ("http", "https") and bool(parsed.hostname) and not parsed.username and not parsed.password
    except ValueError:
        return False


def pick(row, *names) -> str:
    for key in names:
        val = row.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    return ""


def csv_rows(path: Path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        sample = f.read(32768)
        f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(f, dialect=dialect)
        if not reader.fieldnames:
            raise ValueError(f"En-tete CSV absent: {path}")
        yield [x.strip().lstrip("\ufeff") for x in reader.fieldnames], None
        for row in reader:
            if None in row:
                raise ValueError(f"CSV mal forme (colonnes supplementaires) : {path}")
            yield None, {str(k).strip().lstrip("\ufeff"): str(v or "").strip() for k, v in row.items()}


def unique_caa_run(root: Path):
    folders = sorted([d for d in root.iterdir() if d.is_dir() and (d / "normalized_candidates.csv").is_file()]) if root.is_dir() else []
    if not folders:
        raise FileNotFoundError(f"Aucun normalized_candidates.csv dans {root}")
    if len(folders) > 1:
        raise ValueError(f"Plusieurs runs CAA: choisir --caa-run (trouves: {[d.name for d in folders]})")
    return folders[0]


def paths(args):
    base = args.base
    off = args.off or (base / OFF_REL)
    off_qa = args.off_qa or (base / OFF_QA_REL)
    caa = args.caa_run or unique_caa_run(base / CAA_SUBDIR)
    caa_csv = caa / "normalized_candidates.csv"
    caa_manifest = caa / "manifest.json"
    for p in (off, off_qa, caa_csv, caa_manifest):
        if not p.is_file():
            raise FileNotFoundError(p)
    return {"off": off, "off_qa": off_qa, "caa_csv": caa_csv, "caa_manifest": caa_manifest}


def meta_audit(args, scan_rows=500):
    pp = paths(args)
    off_qa = read_json(pp["off_qa"])
    caa = read_json(pp["caa_manifest"])
    report = {"status": "SOURCE_SCHEMA_AUDIT_ONLY_NO_DOCUMENT_CREATED", "source_files": {}, "schemas": {},
              "reported_rights": {"off_source_license": off_qa.get("source_license"),
                                   "caa_permission_note": caa.get("permission_note"),
                                   "caa_data_use_status": caa.get("data_use_status")},
              "source_dates": {"off_download_collected_at_utc": off_qa.get("download_collected_at_utc"),
                               "caa_snapshot_date": caa.get("snapshot_date")},
              "date_policy": "Les fiches produites par build sont datees de leur creation, jamais de la date de notification/collecte initiale.",
              "rights_policy": "Aucun statut de droit n'est deduit automatiquement. build exige un accord explicite pour l'usage interne."}
    for kind, path in (("OFF", pp["off"]), ("CAA_JP", pp["caa_csv"])):
        iterator = csv_rows(path)
        cols, _ = next(iterator)
        count = 0
        present = Counter()
        for _, row in iterator:
            for k, v in row.items():
                if v:
                    present[k] += 1
            count += 1
            if count >= scan_rows:
                break
        report["schemas"][kind] = {"columns": cols, "inspected_rows": count, "nonempty_fields_in_sample": dict(present)}
        report["source_files"][kind] = {"path": str(path), "size_bytes": path.stat().st_size, "sha256": sha(path)}
    return report


def short(text, limit=MAX_CONTENT):
    return " ".join(str(text or "").split())[:limit]


def iso_from_sales_markets(raw):
    # Uniquement pays de commercialisation DECLARES, pas pays de fabrication/lieu d'export.
    data = str(raw or "").lower()
    chunks = [s.strip().strip("\"'[] ") for s in re.split(r"[,;|]", data)]
    mapping = {"fr": {"fr", "en:france", "fr:france", "france"},
               "us": {"us", "en:united-states", "united states", "usa", "états-unis"},
               "jp": {"jp", "en:japan", "japan", "japon"},
               "kr": {"kr", "en:south-korea", "south korea", "korea, republic of"},
               "ae": {"ae", "en:united-arab-emirates", "united arab emirates", "émirats arabes unis"}}
    return [k.upper() for k, variants in mapping.items() if any(item in variants for item in chunks)]


def off_url(row):
    url = pick(row, "source_url", "product_url", "url", "off_url")
    if is_http(url):
        return url, "URL fournie par la source, validite en ligne non verifiee"
    code = pick(row, "code", "barcode", "gtin", "ean", "product_code")
    if re.fullmatch(r"\d{8,14}", code):
        return f"https://world.openfoodfacts.org/product/{code}", "URL canonique reconstruite depuis un code-barres fourni, existence en ligne non verifiee"
    return "", ""


def off_doc(row, today):
    concept = pick(row, "concept_id", "topic_id")
    label = pick(row, "concept_label", "topic_label")
    name = pick(row, "product_name", "product_name_fr", "product_name_en", "product_name_ja", "product")
    code = pick(row, "code", "barcode", "gtin", "ean", "product_code")
    if not concept or not name:
        return None, "no_concept_or_product_name"
    url, url_note = off_url(row)
    if not url:
        return None, "no_verified_source_identifier_for_url"
    if not re.fullmatch(r"[a-zA-Z0-9_\-]{2,100}", concept):
        return None, "invalid_concept_id"
    vals = [
        ("Concept rapproché par la collecte (pas confirmation d'une tendance)", label or concept),
        ("Produit référencé dans Open Food Facts", name),
        ("Code-barres déclaré", code),
        ("Marque déclarée", pick(row, "brands", "brand")),
        ("Catégories", pick(row, "categories", "categories_tags", "categories_en")),
        ("Ingrédients déclarés", pick(row, "ingredients_text", "ingredients_text_fr", "ingredients_text_en", "ingredients")),
        ("Pays de commercialisation déclarés", pick(row, "countries_tags", "countries", "countries_iso2", "declared_sales_countries")),
        ("Dernière modification de la fiche (non date de lancement)", pick(row, "last_modified_t", "last_modified_datetime", "last_modified")),
        ("Portée du document", "Fiche dérivée du snapshot OFF. N'atteste ni une vente, ni un volume, ni une date de lancement."),
        ("Traçabilité URL", url_note),
    ]
    content = "\n".join(f"{a} : {short(b, 850)}" for a, b in vals if b)
    if len(content) < 30:
        return None, "short_content"
    identity = code if code else hashlib.sha256((name + url).encode()).hexdigest()[:14]
    uid = re.sub(r"[^a-zA-Z0-9_\-]", "_", identity)[:60]
    markets = iso_from_sales_markets(pick(row, "countries_tags", "countries", "countries_iso2", "declared_sales_countries"))
    return {"doc_id": f"OFF_{today}_{concept}_{uid}", "title": f"OFF : {short(name, 100)} — fiche interne du {today}",
            "published_at": today, "available_at": today, "source_url": url,
            "rights_status": "internal_use_approved", "source_type": "OFF_DERIVED_SNAPSHOT",
            "topic_ids": [concept.lower()], "markets": markets, "content": content}, None


def is_caa_forbidden(row, manifest):
    fields = [str(row.get("allowed_use_status", "")), str(manifest.get("data_use_status", ""))]
    flagged = any(re.search(r"(forbidden|prohibited|denied|not.allowed|not_approved|do.not.use|no.reuse)", x, re.I) for x in fields)
    return flagged


def caa_doc(row, manifest, today):
    if is_caa_forbidden(row, manifest):
        return None, "explicit_rights_restriction"
    id_ = pick(row, "notification_id")
    name = pick(row, "product_name_ja")
    url = pick(row, "source_url") or str(manifest.get("source_url", "")).strip()
    if not id_ or not name:
        return None, "no_id_or_name"
    if not is_http(url):
        return None, "invalid_or_absent_official_url"
    vals = [
        ("Identifiant de déclaration réglementaire CAA Japon", id_),
        ("Nom japonais déclaré", name),
        ("Description alimentaire déclarée", pick(row, "food_description_ja")),
        ("Catégorie légale déclarée", pick(row, "legal_food_category_ja")),
        ("Composant fonctionnel déclaré", pick(row, "functional_component_ja")),
        ("Source de l'ingrédient fonctionnel", pick(row, "functional_ingredient_source_ja")),
        ("Déclarant", pick(row, "company_name_ja")),
        ("Date de notification, PAS date de publication ni preuve de mise en vente", pick(row, "notification_date")),
        ("Date prévisionnelle de vente annoncée (non vérifiée comme lancement effectif)", pick(row, "planned_sale_start_date")),
        ("Date de retrait déclarée", pick(row, "withdrawal_date")),
        ("Statut retiré à la date d'export", pick(row, "withdrawn_as_of_export")),
        ("Statut commercial rapporté, non preuve de ventes", pick(row, "reported_sales_status_raw_ja")),
        ("Date de révision", pick(row, "revision_date")),
        ("Portée documentaire déclarée par la collecte", pick(row, "evidence_scope")),
        ("Statut de revue de pertinence", pick(row, "relevance_review_status")),
        ("Statut de droit d'usage dans le fichier source", pick(row, "allowed_use_status")),
        ("Nom du fichier source CAA", pick(row, "source_file")),
        ("Empreinte fichier source CAA", pick(row, "source_file_sha256")),
        ("Portée documentaire", "Déclaration réglementaire, pas certification des ventes, ni preuve de succès commercial ni causalité."),
    ]
    content = "\n".join(f"{a} : {short(b, 900)}" for a, b in vals if b)
    uid = hashlib.sha256(id_.encode("utf-8")).hexdigest()[:16]
    return {"doc_id": f"CAA_JP_{today}_{uid}", "title": f"CAA Japon : {short(name, 100)} — fiche interne du {today}",
            "published_at": today, "available_at": today, "source_url": url,
            "rights_status": "internal_use_approved", "source_type": "CAA_JP_DERIVED_SNAPSHOT",
            "topic_ids": [], "markets": ["JP"], "content": content}, None


def collect_docs(pp, today, max_off, max_caa, report):
    off_qa = read_json(pp["off_qa"])
    caa_manifest = read_json(pp["caa_manifest"])
    report["source_snapshots"] = {"OFF": str(off_qa.get("download_collected_at_utc", "")),
                                   "CAA_JP": str(caa_manifest.get("snapshot_date", ""))}
    seen = set()
    for kind, path, limit, converter in (
        ("OFF", pp["off"], max_off, lambda r: off_doc(r, today)),
        ("CAA_JP", pp["caa_csv"], max_caa, lambda r: caa_doc(r, caa_manifest, today)),
    ):
        counts = Counter()
        for names, row in csv_rows(path):
            if row is None:
                report["schemas"][kind] = names
                continue
            counts["rows_examined"] += 1
            doc, reason = converter(row)
            if not doc:
                counts[reason] += 1
                continue
            if doc["doc_id"] in seen:
                counts["duplicate_doc_id"] += 1
                continue
            seen.add(doc["doc_id"])
            yield doc
            counts["documents_created"] += 1
            if counts["documents_created"] >= limit:
                break
        report["counts"][kind] = dict(counts)


def main(argv=None):
    ap = argparse.ArgumentParser(description="SILLAGE M5 OFF+CAA: inspection puis fiches documentaires RAG verifiees")
    ap.add_argument("mode", choices=["inspect", "build"])
    ap.add_argument("--base", type=Path, default=BASE_DEFAULT)
    ap.add_argument("--off", type=Path)
    ap.add_argument("--off-qa", type=Path)
    ap.add_argument("--caa-run", type=Path)
    ap.add_argument("--out", type=Path, required=True, help="Un chemin de fichier NOUVEAU (JSON rapport ou JSONL canonique)")
    ap.add_argument("--max-off", type=int, default=300)
    ap.add_argument("--max-caa", type=int, default=300)
    ap.add_argument("--approve-internal-use", action="store_true", help="Confirme une verification REELLE des droits de reutilisation interne")
    ap.add_argument("--approved-by", default="", help="Identifiant de la personne ayant effectivement verifie les droits")
    args = ap.parse_args(argv)
    if args.out.exists() or (args.mode == "build" and args.out.with_suffix(".report.json").exists()):
        ap.error(f"REFUS D'ECRASEMENT : {args.out}")
    if not 1 <= args.max_off <= 10000 or not 1 <= args.max_caa <= 10000:
        ap.error("--max-off et --max-caa doivent etre compris entre 1 et 10000")
    if args.mode == "inspect":
        report = meta_audit(args)
        if args.out.suffix.lower() != ".json":
            ap.error("En mode inspect, --out doit etre un fichier .json")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"status": report["status"], "schemas": {k: v["columns"] for k,v in report["schemas"].items()}, "out": str(args.out)}, ensure_ascii=False, indent=2))
        return report
    if not args.approve_internal_use or not args.approved_by.strip():
        ap.error("Build refuse : verifier les licences/conditions d'utilisation et fournir --approve-internal-use --approved-by IDENTIFIANT")
    if args.out.suffix.lower() != ".jsonl":
        ap.error("En mode build, --out doit etre un fichier .jsonl")
    pp = paths(args)
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    report = {"status": "RAG_CANONICAL_SNAPSHOT_CREATED", "created_utc": datetime.now(timezone.utc).isoformat(),
              "created_docs_are_internal_snapshot_not_original_published_documents": True,
              "historical_backtest_eligible_before_today": False,
              "source_sha256": {k:sha(p) for k,p in pp.items()},
              "rights_approved_by": args.approved_by.strip(), "rights_scope": "internal_use_approved",
              "reported_source_rights": {
                  "off_source_license": read_json(pp["off_qa"]).get("source_license"),
                  "caa_data_use_status": read_json(pp["caa_manifest"]).get("data_use_status"),
                  "caa_permission_note": read_json(pp["caa_manifest"]).get("permission_note"),
              },
              "schemas": {}, "counts": {}, "max_off": args.max_off, "max_caa": args.max_caa}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    tmp = args.out.with_suffix(".jsonl.tmp")
    count = 0
    try:
        with tmp.open("w", encoding="utf-8", newline="") as f:
            for doc in collect_docs(pp, today, args.max_off, args.max_caa, report):
                f.write(json.dumps(doc, ensure_ascii=False, sort_keys=True) + "\n")
                count += 1
        if not count:
            raise ValueError("Aucun document admissible. Verifier colonnes/identifiants, permissions et URL.")
        tmp.replace(args.out)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    report["n_docs"] = count
    report["output_sha256"] = sha(args.out)
    report["out"] = str(args.out)
    args.out.with_suffix(".report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k:report[k] for k in ("status", "n_docs", "counts", "out", "output_sha256")}, indent=2, ensure_ascii=False))
    return report


if __name__ == "__main__":
    main()
