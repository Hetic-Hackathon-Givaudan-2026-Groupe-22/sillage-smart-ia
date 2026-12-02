# Contrat des données synthétiques M2 V4

## Entrée du modèle (X, labels absents)

`topic_id,country_iso2,period_start,value,normalization_scope_id,source,source_url,query_original,batch_id,is_synthetic,data_status`

- `topic_id` : identifiant artificiel opaque `syn_m2v4_XXXXXX`, unique entre les splits.
- `country_iso2` : `AE`, `FR`, `JP`, `KR`, `US` ; 2 à 5 pays par concept.
- `period_start` : premier jour de chaque mois, de janvier 2019 à octobre 2026.
- `value` : entier artificiel 0–100, normalisé séparément par requête/pays en utilisant **les 94 mois observés uniquement** (pas de fuite temporelle).
- `normalization_scope_id` : identifiant unique par paire concept–pays.
- `source` : `SILLAGE_SYNTH_V1_20261201` (jamais Google Trends).
- `source_url` : vide ; aucune URL réelle prétendue.
- `query_original` : identifiant de requête fictive, jamais un véritable aliment recherché.
- `batch_id` : split synthétique.
- `is_synthetic` : `True`, volontairement bloqué par les fonctions M2 prévues pour du réel.
- `data_status` : `SYNTHETIC_GENERATED`.

**Ne jamais contourner la sécurité du produit pour injecter cette base en entrée réelle :** le script d'évaluation appelle explicitement `normalize_input(reject_synthetic=False)` dans un environnement d'essai isolé, et ne modifie ni le code ni l'artefact du modèle.

## Labels et vérité de synthèse (Y, à garder séparés)

`topic_id,label,label_source,evidence_type` où `label ∈ {buzz,tendance,indetermine}`.

Label obtenu par mécanisme générateur : pic suivi de régression, adoption soutenue, ou cas sans conclusion binaire. Les labels ne résultent **ni des features M2, ni de son score, ni de son clustering**. Même ainsi, ils ne sont pas des labels indépendants de la réalité.

## Horizon future réservé (non utilisable en inférence)

`topic_id,country_iso2,period_start,simulated_future_index` — 12 mois artificiels de novembre 2026 à octobre 2027. Le générateur fixe l'échelle exclusivement sur les 94 mois visibles pour éviter une fuite de normalisation des 12 mois futures vers les entrées.
