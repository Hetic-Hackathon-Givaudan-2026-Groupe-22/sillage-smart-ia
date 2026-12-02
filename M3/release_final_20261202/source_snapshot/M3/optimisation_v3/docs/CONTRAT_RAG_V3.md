# SILLAGE — Contrat de restitution V3 pour M5/RAG

Ce supplément *n'écrase pas* le payload M3 V2. Il ajoute `m3_persistence_v3` à chaque observation (concept, pays, mois). Champs importants :

- `decision_6m_raw_statistical_model` : décision du classifieur statistique (`PERSISTANCE_PROBABLE`, `ESSOUFFLEMENT_PROBABLE`, `REVUE_INCERTITUDE`, `ABSTENTION_QUALITE`).
- `decision_agent_secure` : sortie métier prudente (`MAINTIEN_RELATIF_PROBABLE_6M`, `RISQUE_ESSOUFFLEMENT_A_VERIFIER`, `REVUE_M2_NON_VALIDEE`, `REVUE_INCERTITUDE`, `ABSTENTION_QUALITE`).
- `score_not_calibrated` : score technique, **pas une probabilité validée**.
- `rag_sentence_fr` : formulation admissible, à relier aux sources.
- `evidence_normalization_scope`, `evidence_source_url`, `source_gt_sha256`, `model_sha256` : provenance.
- `horizon_months=6`, `duration_exact_months_known=false`, `requires_independent_validation=true`.

Règles pour le LLM : **ne jamais prétendre** que la durée commerciale d'une tendance est établie, que des ventes sont mesurées, que 6 mois au-delà ont été prédits, que l'AUC / l'accuracy de développement sont des garanties, ou que la classification M2 globale correspond à chaque pays.

Le LLM doit préserver `REVUE_M2_NON_VALIDEE`, `ABSTENTION_QUALITE` et `RISQUE_ESSOUFFLEMENT_A_VERIFIER` ; ne pas transformer un signal à vérifier en conseil commercial ferme.
