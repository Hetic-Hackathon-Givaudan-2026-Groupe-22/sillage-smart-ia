# M3 — Comparaison opérationnelle M1 → M2 → CNN V1 (aucun entraînement)

## Objectif

Vérifier sur les vrais historiques disponibles au **31 octobre 2026** si les sorties du pipeline M1 → M2 changent **l'exploitation** des prévisions CNN, sans prétendre qu'elles améliorent les valeurs numériques ou l'accuracy.

- **CNN V1 gelé** : GT150 24 mois, horizons M+1/M+3/M+6, modèle SHA `bd9a366d7c7d7019b5d0ee25ba5e7071c0cddb649badc20684b9efd03e4bcf62`.
- **M2 V4.3 gelé** : modèle SHA `5332338396a67789fabc31125d547060b19f403976eb40aae96f277f85653f04`.
- **M1** : dernier événement du lot P0 historique Google Trends (4 concepts). Les signaux M1 historiques ne sont **pas des signaux nouveaux d'octobre 2026**.
- **GT150** : données réelles disponibles de 2019-01 à 2026-10. Les concepts du split TEST sont exclus.

## Exécution Windows / Git Bash

```bash
cd ~/Projects/Givaudan/sillage-ia
py -3.12 M3/integration_m1_m2_eval/compare_pipeline.py --run-id integration_courante_001
```

Pré-requis : `py -3.12 -m pip install -r M2/SILLAGE_M2_V4/requirements.txt` et `py -3.12 -m pip install -r M3/requirements_cnn.txt`. Le CNN et M2 doivent déjà être présents dans leurs dossiers `runs` d'origine.

## Résultats

Le dossier `M3/integration_m1_m2_eval/runs/integration_courante_001` contient :

- `rapport_comparaison.json` : compteurs de couverture, taux de revue, intégrité, limites.
- `comparaison_par_concept_pays_horizon.csv` : CNN brut, décision M2, politique d'affichage, prévision visible ou masquée.
- `predictions_m2_courantes.csv` : M2 gelé calculé sur les historiques GT150 arrêtés à 2026-10.
- `concepts_m1_selectionnes.csv` : détections M1, dates, split d'origine.

## Interprétation et interdictions

**Ce test ne mesure PAS le gain MAE de M3 + M2**. Il ne fait aucun nouvel apprentissage ; il applique une **politique d'affichage** :

- M2 `CLASSIFICATION_EXPLOITABLE_SOUS_RESERVE_VALIDATION_METIER` : afficher la prévision CNN inchangée, accompagnée du statut M2.
- Autres statuts M2 : conserver la prévision brute pour audit mais ne pas la rendre automatiquement exploitable avant revue.

La classification globale de M2 est par **concept** ; le CNN est par **concept × pays × horizon**. Les sorties M2 ne sont pas injectées dans le CNN V1, dont l'architecture ne prévoit pas ces entrées.

Pour comparer des MAE réellement, il faudrait entraîner un **nouveau M3 enrichi** sur des caractéristiques M2 disponibles **à la date T**, sans entraînement de M2 sur des données postérieures à T ; impossible à affirmer avec notre M2 V4.3 déjà ajusté jusqu'à octobre 2026. Alternative : évaluation prospective sur de nouveaux mois arrivant après octobre 2026, avec modèles figés.
