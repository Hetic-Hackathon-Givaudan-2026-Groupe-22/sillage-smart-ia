from pathlib import Path
import json,sys,copy
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import consolider_agent as c

DATA=Path(__file__).resolve().parents[1]/'examples'/'example_real_pistachio_AE.json'

def row():
    return json.loads(DATA.read_text(encoding='utf-8'))

def test_trajectory_consistency():
    r=row()
    assert c.six_month_rule(r['trajectory_exploratory_v2'],r['threshold_reference_index']) is True
    out=c.consolidate(r)
    assert out['decision_final']=='REVUE_INCERTITUDE'
    assert 'V2_CLASSIFIER_VS_V2_TRAJECTORY' in out['warnings']
    assert out['human_decision_required'] is True
    assert out['score_is_calibrated'] is False
    assert out['documentary_rag']['status']=='NOT_YET_RETRIEVED'

def test_block_m2_overrides_v3():
    r=row();r['m2_context']['operational_gate']='REVUE_AMBIGUITE';r['m3_persistence_v3']['decision_6m_raw_statistical_model']='PERSISTANCE_PROBABLE'
    assert c.consolidate(r)['decision_final']=='REVUE_M2_NON_VALIDEE'

def test_qa_overrides_all():
    r=row();r['m3_persistence_v3']['quality_gate_24_months']=False;r['m3_persistence_v3']['decision_6m_raw_statistical_model']='ABSTENTION_QUALITE'
    assert c.consolidate(r)['decision_final']=='ABSTENTION_QUALITE'

def test_opposite_models_review():
    r=row();r['m3_persistence_v3']['decision_6m_raw_statistical_model']='PERSISTANCE_PROBABLE'
    assert c.consolidate(r)['decision_final']=='REVUE_MODELES_CONTRADICTOIRES'

def test_invalid_gt_provenance_rejected():
    r=row();r['m3_persistence_v3']['source_gt_sha256']='bad'
    try:c.consolidate(r)
    except ValueError:pass
    else:raise AssertionError('hash mismatch not caught')

def test_invalid_trajectory_declaration_rejected():
    r=row();r['predicted_six_month_rule_by_trajectory']=False
    try:c.consolidate(r)
    except ValueError:pass
    else:raise AssertionError('trajectory contradiction not caught')
