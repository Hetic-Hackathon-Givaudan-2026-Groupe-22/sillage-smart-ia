# SILLAGE — Validation M1 → M2 V4.3 sans réentraînement

Cette étape est un **test de raccordement technique**, pas une validation de précision métier. Le modèle V4.3 original reste gelé.

- [Rapport PDF](docs/VALIDATION_TECHNIQUE_M1_M2_V43_2026-12-02.pdf)
- [Rapport Markdown](docs/VALIDATION_TECHNIQUE_M1_M2_V43_2026-12-02.md)
- [Trace JSON du rapport console](validation/rapport_validation_m1_p0_001_20261202.json)
- [Script d'inférence sans fit](valider_m1_m2.py)
- [Extrait de 4 signaux P0 réels](m1_p0_4_signaux_reels_extrait.csv)

Les résultats observés le 02/12/2026 : **4/4 concepts M1 raccordés et traités ; 2 décisions exploitables sous réserve ; 2 revues d'ambiguïté ; aucun refit**. Les séries GT150 sont coupées aux dates M1 avant l'inférence. Absence de labels indépendants : `accuracy_reelle=null`. Le modèle V4.3 a été entraîné sur l'historique jusqu'à octobre 2026 ; cette expérience rétrospective **n'établit pas** une performance prospective sans fuite.

## Reproduire (Git Bash)

```bash
cd ~/Projects/Givaudan/sillage-ia
py -3.12 M2/integration_m1/valider_m1_m2.py --run-id m1_p0_rejeu_002
```

Fichiers requis : `M2/data/collecte_gt150/GT150_TECH_20261201T115640Z/csv/02_M3_M4_SERIES_94MOIS_TECH_PASS.csv` et `M2/SILLAGE_M2_V4/v43/runs/v43_dev_001/01_models/modele_v43.joblib`.

Le script conserve les résultats détaillés dans `runs/` (ignorés par Git afin de ne pas publier automatiquement les grandes copies). Le JSON dans `validation/` retranscrit les **métriques de la console fournies**, en remplaçant seulement le chemin Windows absolu par un chemin relatif pour la publication.

Provenance du lot historique M1 : [dépôt `example-rag` / signaux P0 M1 v0.3](https://github.com/Hetic-Hackathon-Givaudan-2026-Groupe-22/example-rag/blob/docs/roua-data-provenance-2026-12-01/sillage-ml/lot02_google_trends/artifacts/google_trends/lot02_P0_M1_statistical_v03/signals.csv). Le P0 contient 56 événements source ; le test utilise **4 lignes, dernières détections pour quatre concepts**.
