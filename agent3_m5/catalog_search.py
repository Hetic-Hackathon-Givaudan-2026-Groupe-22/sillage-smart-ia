"""Read-only exploratory OFF/CAA catalog; no promotion to approved RAG evidence."""
import json
import re
import sqlite3
import unicodedata
from pathlib import Path
from urllib.parse import urlparse
from .multilingual_search import ALIASES, normalize

DB = Path(__file__).resolve().parent / "data/catalog.sqlite3"

def parse_json(value, default):
    try:
        x = json.loads(value or "")
        return x if isinstance(x, type(default)) else default
    except (ValueError, TypeError):
        return default

def canonical(s):
    return "".join(c for c in unicodedata.normalize("NFKD", normalize(s))
                   if not (unicodedata.combining(c) and ord(c) not in (0x3099,0x309A)))

def aliases_for(topic):
    return sorted({canonical(a) for a in ALIASES.get(topic, [topic.replace("_"," ")]) if a})

def matches(text, aliases):
    value = canonical(text)
    found = []
    for alias in aliases:
        # Latin aliases must match words; CJK/Arabic labels can be embedded.
        pattern = (r"(?<!\w)" + re.escape(alias) + r"(?!\w)"
                   if alias.isascii() else re.escape(alias))
        if re.search(pattern,value):
            found.append(alias)
    return found

def field(meta, content, keys, labels=()):
    for obj in (meta, meta.get("metadata"), meta.get("raw"), meta.get("source_record")):
        if not isinstance(obj,dict):
            continue
        for key in keys:
            v = obj.get(key)
            if isinstance(v,str) and v.strip():
                return v.strip()
    # Only explicit named fields, not matches anywhere in free text.
    for line in (content or "").splitlines():
        name, sep, value = line.partition(":")
        if sep and canonical(name.strip()) in {canonical(x) for x in labels} and value.strip():
            return value.strip()
    return None

def identity(source, doc_id, url, metadata, content):
    if source == "OFF":
        code = field(metadata,content,("code","barcode","gtin","ean","product_code"),("Code-barres déclaré","Code-barres","code","barcode"))
        u = urlparse(url or "")
        m = re.search(r"/product/(\d+)(?:/|$)",u.path) if u.hostname and (u.hostname=="openfoodfacts.org" or u.hostname.endswith(".openfoodfacts.org")) else None
        if m:
            return ("OFF",m.group(1)),m.group(1)
        if code and code.isdigit():
            return ("OFF",code),code
    if source == "CAA":
        code = field(metadata,content,("notification_id",),("Identifiant de déclaration réglementaire CAA Japon","notification_id"))
        if code:
            return ("CAA",code),code
    return (source,doc_id),None

def product_fields(source,meta,content,aliases):
    ingredients = field(meta,content,("ingredients_text","ingredients_text_fr","ingredients_text_en","ingredients"),
                        ("Ingrédients déclarés","Ingrédients","Ingredients","ingredients_text","ingredients_text_fr","ingredients_text_en"))
    component = field(meta,content,("functional_component_ja",),("Composant fonctionnel déclaré","functional_component_ja"))
    # CAA components are not a complete ingredient list.
    evidence = ingredients if source=="OFF" else component
    matched = matches(evidence,aliases) if evidence else []
    return {
        "brand":field(meta,content,("brands","brand"),("Marque déclarée","Marque","brands","brand")),
        "category":field(meta,content,("categories","categories_tags","categories_en","legal_food_category_ja"),
                         ("Catégories","Catégorie","categories","Catégorie légale déclarée")),
        "ingredients_text":ingredients if source=="OFF" else None,
        "declared_functional_component":component if source=="CAA" else None,
        "matched_composition_terms":matched,
        "composition_status":("DECLARED_FIELD_TEXT_MATCH_REVIEW_REQUIRED" if matched else
                              "DECLARED_FIELD_NO_MATCH" if evidence else "DECLARED_FIELD_UNAVAILABLE"),
        "ingredient_presence_verified":False,
        "product_record_modified_at":field(meta,content,("last_modified_datetime","last_modified_t","last_modified"),
                  ("Dernière modification de la fiche (non date de lancement)","last_modified_t","last_modified_datetime")),
        "notification_date":field(meta,content,("notification_date",),
                   ("Date de notification, PAS date de publication ni preuve de mise en vente","notification_date")),
        "published_at":None,
        "available_at":meta.get("available_at") if isinstance(meta.get("available_at"),str) else None,
    }

def search_catalog(topic_id: str, limit: int = 10):
    if not 2 <= len(topic_id) <= 100:
        raise ValueError("topic_id invalide")
    if not 1 <= limit <= 20:
        raise ValueError("limit invalide")
    if not DB.is_file():
        raise FileNotFoundError(DB)
    aliases = aliases_for(topic_id)
    counts = {"OFF":0,"CAA":0}
    unique = {"OFF":set(),"CAA":set()}
    # Keep one best row per identity; never merge conflicting ingredient lists.
    best = {}
    with sqlite3.connect(DB.resolve().as_uri()+"?mode=ro",uri=True) as db:
        cursor = db.execute("SELECT source,doc_id,title,content,source_url,rights_status,review_status,topic_ids,markets,metadata_json FROM candidates ORDER BY source,doc_id")
        for source, doc_id, title, content, url, rights, review, topics_json, markets_json, meta_json in cursor:
            if source not in counts:
                continue
            topics = parse_json(topics_json,[])
            if matches(title,aliases):
                match = "TITLE"
            elif topic_id in topics:
                match = "CONCEPT_CANDIDATE"
            elif matches(content,aliases):
                match = "CONTENT"
            else:
                continue
            counts[source] += 1
            meta = parse_json(meta_json,{})
            key,code = identity(source,doc_id,url,meta,content)
            unique[source].add(key)
            fields = product_fields(source,meta,content,aliases)
            rank = (bool((title or "").strip()),
                    rights == "internal_use_approved" and bool(fields["matched_composition_terms"]),
                    match == "TITLE", bool(fields["matched_composition_terms"]))
            item = {"source":source,"doc_id":doc_id,"title":title,"source_url":url,
                    "match_type":match,"review_status":review,"rights_status":rights,
                    "evidence_status":"UNVERIFIED_CANDIDATE","source_product_id":code,
                    "markets_declared":parse_json(markets_json,[]),**fields}
            # Rights are not automatically approved. Expose field values only for
            # approved internal-use records; pending records remain link-only.
            if rights != "internal_use_approved":
                for k in ("ingredients_text","declared_functional_component","brand","category"):
                    item[k] = None
                item["composition_status"] = ("DECLARED_FIELD_MATCH_PENDING_RIGHTS_REVIEW"
                                              if fields["matched_composition_terms"] else "PENDING_RIGHTS_REVIEW")
                item["matched_composition_terms"] = []
            if key not in best or rank > best[key][0]:
                best[key]=(rank,item)
    ranked = sorted(best.values(),key=lambda x:x[0],reverse=True)
    by_source={s:[item for _,item in ranked if item["source"]==s][:limit] for s in counts}
    return {"topic_id":topic_id,"counts":counts,
            "unique_candidate_counts":{s:len(ids) for s,ids in unique.items()},
            "counts_unit":"MATCHING_CATALOG_ROWS_NOT_UNIQUE_PRODUCTS",
            "results":[item for _,item in ranked[:limit]],
            "results_by_source":by_source,"aliases_used":aliases,
            "status":"EXPLORATORY_NOT_RAG_EVIDENCE","catalog_database":"OFF_CAA_SQLITE",
            "historical_availability_verified":False,"human_review_required":True}
