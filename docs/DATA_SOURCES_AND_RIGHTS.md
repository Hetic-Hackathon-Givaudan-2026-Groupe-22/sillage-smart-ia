# Modèles, données et provenance

**Manifeste calculé à partir des fichiers réels à la date de préparation.** Les empreintes vérifiées garantissent l'identité des fichiers, non leur licence de redistribution.

## Neuf ressources de l'inférence gelée Agent 1

| Rôle | Chemin relatif | Intégrité | Taille (Mio) |
|---|---|---|---:|
| `gt` | `M2/data/collecte_gt150/GT150_TECH_20261201T115640Z/csv/02_M3_M4_SERIES_94MOIS_TECH_PASS.csv` | `MATCH` | 16.60 |
| `m2_model` | `M2/SILLAGE_M2_V4/v43/runs/v43_dev_001/01_models/modele_v43.joblib` | `MATCH` | 0.32 |
| `m1_events` | `M2/integration_m1/m1_p0_4_signaux_reels_extrait.csv` | `PRESENCE_ONLY` | 0.00 |
| `v1` | `M3/release_final_20261202/frozen_models/cnn_v1_frozen.pt` | `MATCH` | 0.04 |
| `v2` | `M3/release_final_20261202/frozen_models/cnn_v2_persistence_frozen.pt` | `MATCH` | 0.05 |
| `v2_logistic` | `M3/release_final_20261202/frozen_models/v2_logistic_portable_frozen.json` | `MATCH` | 0.00 |
| `v2_manifest` | `M3/persistance_v2/pretrained/rapport_validation_real.json` | `PRESENCE_ONLY` | 0.01 |
| `v3` | `M3/release_final_20261202/frozen_models/v3_hgb_frozen.joblib` | `MATCH` | 0.11 |
| `v3_report` | `M3/optimisation_v3/pretrained/real_train94_oof_v3/rapport_v3.json` | `PRESENCE_ONLY` | 0.01 |

Les SHA-256 réels et attendus sont conservés dans le fichier local `release_review/RELEASE_SOURCE_OF_TRUTH.json`. La publication des poids `.pt`/`.joblib` et des données CSV reste soumise à autorisation explicite. Le fichier `agent1_release/settings.py` décrit les chemins d'exécution par défaut.

## Référentiels

- **GT150** : données de recherche normalisées, bornées par le dernier snapshot vérifié ; elles ne mesurent ni ventes, ni causalité. Le CSV attendu pour le runtime est identifié par empreinte exacte.
- **OFF** : 65 150 candidats dans le catalogue local audité ; données et droits de republication à vérifier selon les exports utilisés.
- **CAA** : 11 680 candidats dans le catalogue local audité ; présence dans un registre de déclarations ≠ preuve de vente.
- **ChromaDB** : base de vecteurs à construire localement à partir d'un corpus admissible ; ne pas publier un index non vérifié.
- **Note interne pistachio (2026-12-02)** : document dérivé des résultats des agents ; `internal_use_approved` ne signifie pas publication publique autorisée ; aucune validation externe indépendante.

## Reproductibilité

Une installation depuis un clone ne sera complète qu'après soit (1) livraison autorisée des artefacts avec leurs SHA-256, soit (2) une procédure d'acquisition autorisée et vérifiée. Le succès local actuel ne suffit pas à démontrer ce point.

## Traçabilité des autorisations

Les décisions doivent figurer dans `release_review/PUBLICATION_ASSET_REGISTER.csv` **local**, avec preuve de licence/autorisation et mode de livraison. Ne jamais valider `APPROVED_PUBLIC` par défaut.
