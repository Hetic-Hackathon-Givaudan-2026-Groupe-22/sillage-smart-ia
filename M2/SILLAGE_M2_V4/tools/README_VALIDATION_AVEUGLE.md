# SILLAGE M2 V4 — test indépendant sur les 23 concepts

## Installation
Décompresser l'archive dans `~/Projects/Givaudan` (fusionner le dossier `SILLAGE_M2_V4` ; **ne pas écraser les fichiers existants**). L'archive ne contient que `tools/preparer_validation_aveugle.py` et cette documentation.

## Créer le lot d'annotation aveugle

```bash
cd ~/Projects/Givaudan
py -3.12 SILLAGE_M2_V4/tools/preparer_validation_aveugle.py prepare
```

Le dossier `SILLAGE_M2_V4/validation_independante/lot_test_23_v1/` contient :

- `series_test_sans_predictions.csv` : les courbes originales des 23 concepts TEST, sans scores ni classes M2 ;
- `courbes/` : une figure par concept (si matplotlib est installé) ;
- `annotations_annotateur_A.csv` et `annotations_annotateur_B.csv` : formulaires vides pour deux personnes ;
- `arbitrage_si_desaccord.csv` : arbitrage indépendant si les labels A/B diffèrent ;
- `protocole_annotation.json` : règles et traçabilité.

Les fichiers A/B doivent être remplis **sans consulter les sorties M2**, idéalement par deux annotateurs distincts disposant d'éléments métier indépendants. Renseigner `label=buzz`, `label=tendance` ou `label=indetermine`. Les décisions doivent être justifiées, avec une source externe et une date si possible. Si une preuve manque, ne pas inventer la classe.

Cette évaluation de classification à octobre 2026 n'est pas une validation *prospective* de prédictions 2024. Les données Google Trends sont normalisées rétrospectivement.

## Comparer les annotations et produire les labels finaux

```bash
py -3.12 SILLAGE_M2_V4/tools/preparer_validation_aveugle.py consensus --review-id revue_001
```

Si 23/23 labels sont résolus, le script crée `revues/revue_001/labels_test_23_pour_evaluation.csv` (colonnes `topic_id,label`). Sinon : **aucune évaluation n'est lancée** ; voir `desaccords_et_non_renseignes.csv`. En cas de correction d'annotation, utiliser `--review-id revue_002`, sans écraser la première revue.

## Évaluation finale sur le modèle V4 déjà entraîné

```bash
py -3.12 SILLAGE_M2_V4/run_m2_v4.py evaluate-external \
  --run-id essai_001 \
  --labels SILLAGE_M2_V4/validation_independante/lot_test_23_v1/revues/revue_001/labels_test_23_pour_evaluation.csv \
  --annotation-protocol "Deux annotateurs aveugles; arbitrage indépendant; preuves consignées" \
  --out SILLAGE_M2_V4/runs/essai_001/04_validation_externe
```

**Ne pas modifier les paramètres du modèle après avoir consulté les résultats TEST.** Toute modification exige un autre test final avec de nouvelles données, et non la réutilisation opportuniste des 23 exemples.
