from sillage_traceability import m1_trace, model_scores, acquisition_trace, number

def test_scores_and_scope():
    c={"as_of_month":"2026-10","m1":{"parameters":{"growth_lag":4}},
       "agent1":{"audit":{"m2_by_topic":[{"topic_id":"baklava","as_of_month":"2026-10","risque_ambiguite_synthetique_non_calibre":0.42}]}}}
    r={"topic_id":"baklava","country_iso2":"AE","m1_detection":{"last_detection_date":"2026-08"},
       "observed_source":{"normalization_scope":"scope-A","url":"https://example.test"},
       "score_v3_uncalibrated":0.568536}
    e={"date":"2026-07-01","robust_z":3.4,"growth_lag":0.5}
    index={("baklava","AE","scope-A"):[e],("baklava","KR","scope-A"):[{"date":"2026-08-01","robust_z":9}]}
    trace=m1_trace(c,r,index)
    assert trace["market_event"]==e
    scores=model_scores(r,trace,c)
    assert scores["m1_robust_z"]==3.4
    assert scores["m2_synthetic_ambiguity_risk_uncalibrated"]==0.42
    assert scores["global_confidence_score"] is None
    assert scores["m3_v2"] is None
    assert m1_trace(c,r,{})["market_event"] is None
    assert number(float("nan")) is None

def test_collection_date_exact_match_only():
    r={"topic_id":"baklava","country_iso2":"AE","observed_source":{"normalization_scope":"scope-A","url":"https://example.test"}}
    key=("baklava","AE","scope-A","https://example.test")
    row={"collection_date":"2026-12-01","value":8.0}
    assert acquisition_trace(r,8,{key:[row]})["collection_date"]=="2026-12-01"
    assert acquisition_trace(r,9,{key:[row]})["collection_date"] is None
    assert acquisition_trace(r,8,{key:[row,row]})["collection_date"] is None
