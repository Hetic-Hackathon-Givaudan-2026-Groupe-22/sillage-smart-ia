import json
import sqlite3
from agent3_m5 import catalog_search as c

def test_unique_and_rights(tmp_path,monkeypatch):
    p=tmp_path/"catalog.sqlite3"
    monkeypatch.setattr(c,"DB",p)
    with sqlite3.connect(p) as db:
        db.execute("CREATE TABLE candidates(source,doc_id,title,content,source_url,rights_status,review_status,topic_ids,markets,metadata_json)")
        rows=[
            ("OFF","a","Matcha tea","","https://world.openfoodfacts.org/product/00123","PENDING_REVIEW","review","[]","[]",json.dumps({"ingredients_text":"water, matcha"})),
            ("OFF","b","Matcha tea","","https://world.openfoodfacts.org/product/00123","PENDING_REVIEW","review","[]","[]","{}"),
            ("OFF","c","Drink","","https://world.openfoodfacts.org/product/00456","internal_use_approved","review",'["matcha"]',"[]",json.dumps({"ingredients_text":"water, matcha"})),
            ("CAA","d","抹茶","","https://example.test/notification","internal_use_approved","review","[]",'["JP"]',json.dumps({"notification_id":"ABC","functional_component_ja":"抹茶"})),
        ]
        db.executemany("INSERT INTO candidates VALUES (?,?,?,?,?,?,?,?,?,?)",rows)
    d=c.search_catalog("matcha")
    assert d["counts"]=={"OFF":3,"CAA":1}
    assert d["unique_candidate_counts"]=={"OFF":2,"CAA":1}
    assert len(d["results"])==3
    a=next(x for x in d["results"] if x["source_product_id"]=="00123")
    assert a["ingredients_text"] is None
    assert a["composition_status"]=="DECLARED_FIELD_MATCH_PENDING_RIGHTS_REVIEW"
    b=next(x for x in d["results"] if x["source_product_id"]=="00456")
    assert b["ingredients_text"]=="water, matcha"
    assert b["ingredient_presence_verified"] is False
    assert d["results_by_source"]["CAA"][0]["ingredients_text"] is None
    assert c.search_catalog("unknown_food_test")["results"]==[]

def test_matching():
    assert c.matches("Açaí bowl",c.aliases_for("acai_bowl"))
    assert not c.matches("matchabox",c.aliases_for("matcha"))
    assert c.matches("抹茶飲料",c.aliases_for("matcha"))
