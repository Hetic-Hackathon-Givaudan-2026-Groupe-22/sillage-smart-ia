# Correctif ciblé du préflight TEST23 — 2 décembre 2026

**Ce correctif ne modifie aucun poids de modèle, aucune partition, aucun seuil, aucune valeur TEST.**

## Deux échecs diagnostiqués

1. `v2_logistic` : le SHA-256 attendu dans `test23.py` comportait **56 caractères** au lieu de **64** ; les huit caractères `20b69f5f` manquaient. Le SHA vérifié est `df6477f61d1773105c37074fc1c4d5d9f5c20b69f5f829bfde4a0ce2fa6bda0c`. Le fichier existant est correct ; **ne pas le modifier**.
2. La vérification V1 comparait les poids entraînés au CSV `M3/resultats_phase2_cnn_w24/predictions_validation.csv`, qui produit un écart maximal de **8,873797** points sur le PC. Les poids gelés V1 (SHA-256 `bd9a366d7c7d7019b5d0ee25ba5e7071c0cddb649badc20684b9efd03e4bcf62`) reproduisent pourtant précisément la **référence originelle** des 3 224 prédictions de validation ; écart maximal observé ici **0,000019** point ; MAE à M+1, M+3, M+6 : 5,2550 / 7,0529 / 7,4826. Cette référence est fournie séparément dans `references/cnn1d_v1_validation_reference_verified.csv` (SHA-256 `a530c5401e8d57507147763798c46354d59530a8ddefaf788dfe1d0e956931e8`). Elle est verrouillée par hash dans le préflight et le gel. Le manifeste d’entraînement V1 originel est également conservé et verrouillé (`references/cnn1d_v1_manifest_original_verified.json` ; SHA-256 `c9d64566d425de54e932d168352c279c62cba33cc56906456f3df05e89625af5`).

Nous **n'écrasons pas** l'ancien CSV discordant. Le préflight inscrit `legacy_reference_mismatch` et l'empreinte de l'ancien CSV pour permettre un audit. Les scores du futur TEST seront calculés à partir des modèles gelés, non des CSV historiques.

## Installation sur Windows / Git Bash

Extraire le ZIP correctif à la racine `sillage-ia`. Remplacer uniquement `M3/test23_final/src/test23.py` et `M3/test23_final/tests/test_validation_reproduction_real.py`. Ajouter les deux références dans `M3/test23_final/references/` et ce document.

Puis :

```bash
cd ~/Projects/Givaudan/sillage-ia
py -3.12 -m pytest M3/test23_final/tests/test_validation_reproduction_real.py -q
py -3.12 M3/test23_final/src/test23.py preflight --out M3/test23_final/runs/preflight_fix001
```

Ne pas utiliser les répertoires `freeze`, `predict`, `score` avant revue complète du préflight et approbation par une personne responsable. Le TEST23 demeure **non ouvert** tant qu'on reste sur les deux commandes ci-dessus.

## Interprétation et prudence

Ce correctif répare la vérification de provenance et ajoute une reproduction empirique V1 au préflight. Il ne prouve pas l'absence de fuite due à la normalisation rétrospective Google Trends, ni la fiabilité commerciale du modèle. La discordance du CSV historique doit rester documentée dans l'audit.
