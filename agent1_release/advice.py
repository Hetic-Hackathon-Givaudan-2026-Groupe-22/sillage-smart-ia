"""Backward-compatible representation for the 6 status codes in frozen V3.1."""
from agent_v1.core import build_advice


def explain(case,question='',top_k=4):
    if case['decision_final']=='REVUE_MODELES_CONTRADICTOIRES':
        safe=dict(case,decision_final='REVUE_INCERTITUDE')
        advice=build_advice(safe,question,top_k)
        advice['decision_final']='REVUE_MODELES_CONTRADICTOIRES'
        advice['analysis_deterministic']=(
            'M2/V2/V3 donnent des indications contradictoires. Aucune conclusion de '
            'persistance ou d’essoufflement ne doit être formulée sans revue humaine.')
        advice['m3_disagreements']=case.get('warnings',[])
        return advice
    return build_advice(case,question,top_k)
