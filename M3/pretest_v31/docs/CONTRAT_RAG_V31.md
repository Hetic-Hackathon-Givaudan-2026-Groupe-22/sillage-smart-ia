# Contrat RAG — SILLAGE M3 V3.1 (aide à la décision humaine)

La propriété `decision_final` est la conclusion statistique unique que l'agent
peut **présenter comme signal**, jamais comme décision commerciale imposée.

| Clé | Sémantique |
|---|---|
| `topic_id`, `country_iso2`, `as_of_month` | Identité, géographie et date disponibles |
| `forecast_horizon_months=6` | Horizon d'analyse, PAS durée exacte |
| `decision_final` | Une valeur de la liste de statuts ci-dessous |
| `human_decision_required=true` | Approbation humaine obligatoire pour l'action |
| `review_required_before_business_action=true` | Rappel du besoin de décision humaine pour TOUT statut |
| `additional_model_review_required` | Revue supplémentaire quand statut n'est pas un maintien non bloqué |
| `provenance` | Hash des modèles/données, URL observation, portée de normalisation |
| `model_history` | Résultats V1/V2/V3 conservés pour justification (ne remplace PAS decision_final) |
| `warnings` | Divergences, notamment trajectoire V2 vs classifieur V2 |
| `documentary_rag` | `NOT_YET_RETRIEVED` jusqu'à une vraie recherche documentaire |

Statuts autorisés : `MAINTIEN_RELATIF_PROBABLE_6M`,
`RISQUE_ESSOUFFLEMENT_A_VERIFIER`, `REVUE_INCERTITUDE`,
`REVUE_MODELES_CONTRADICTOIRES`, `REVUE_M2_NON_VALIDEE`, `ABSTENTION_QUALITE`.

**Gates :** QA insuffisante > M2 non validé > V2/V3 explicitement opposés >
statut V3. Aucune recommandation commerciale ne doit être générée
sans vérification documentaire et décision humaine. Les désaccords
V1/V2 numériques sont consignés comme **diagnostics descriptifs** ; le seuil
d'alerte de 10 points n'est pas un seuil de fiabilité statistique validé.

## Textes conseillés

- Maintien : « Les signaux de recherche favorisent un maintien relatif à l'horizon de six mois ; des preuves documentaires et une revue métier restent nécessaires. »
- Essoufflement : « Risque d'essoufflement à vérifier. Cette alerte n'est pas une certitude ni une recommandation d'abandonner un concept. »
- Incertitude / désaccord / QA : « Aucune conclusion automatique justifiée ; retour à l'analyste. »

Le RAG doit adjoindre des sources **réellement retrouvées** avec titre, date,
auteur, URL/chemin et passage exact. Les références aux URLs Google Trends
prouvent la provenance d'un indice, pas la fiabilité indépendante d'une
prévision. Aucun document extérieur n'est fourni par ce pack.
