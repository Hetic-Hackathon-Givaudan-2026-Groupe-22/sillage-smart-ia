# SILLAGE — Module M2 V4.3 | Livraison Git + dossier technique

**Version évaluée :** M2 V4.3 (`v43_dev_001`, 1er décembre 2026).
**Statut :** GO pour intégration **expérimentale** M2 → M3 ; aucune certification de précision commerciale sur vrais concepts.

## Ouvrir en premier

- **[Rapport académique corrigé — PDF](docs/RAPPORT_TECHNIQUE_INTEGRAL_M2_V43.pdf)** — rédaction universitaire, preuves, matrices, courbes, limites et perspectives.
- **[Source LaTeX du rapport](docs/RAPPORT_TECHNIQUE_INTEGRAL_M2_V43.tex)** — document compilable avec XeLaTeX et `figures/`.
- **[Rapport technique intégral V2 → V4.3](docs/RAPPORT_TECHNIQUE_INTEGRAL_M2_V43.md)** — provenance, stratégie, tests, métriques, matrices et courbes, limites, feuille de route.
- **[Model Card V4.3](docs/MODEL_CARD_V43.md)** — modèles, contrôles qualité, usage et interdictions d'interprétation.
- **[Réentraînement / packaging](docs/REENTRAINEMENT_ET_REPRODUCTION.md)** — étapes exactes sous Windows Git Bash.
- **[Publier sur Git](docs/DEPOT_GIT_SECURITE.md)** — conserver les anciens travaux et éviter les exports réels.
- **[Inventaire des éléments disponibles/manquants](docs/INVENTAIRE_AUDITE.md)**.

## Ce que contient le dossier

- `SILLAGE_M2_V4/` : vrai code V4, V4.1, V4.2 + augmentation, V4.3, tests, générateur et scripts d'évaluation. Les scripts ne sont pas des exemples inventés.
- `historique_codes/` : V3, V3.1, V3.2 et documents méthodologiques antérieurs.
- `resultats/final_200/` : les **sept CSV/JSON exacts** remis après ouverture du test réservé V4.3.
- `figures/` : matrice de confusion, accuracy par scénario, statuts, courbes individuelles des cinq erreurs, neuf exemples de scénarios.
- `tools/verifier_release.py` : contrôles de cohérence et de sûreté du pack Git.
- `tools/collecter_artefacts_locaux.py` : récupère depuis **ton PC** les données GT150 **véritables** et le vrai modèle historique, après vérification.
- `tools/creer_archive_privee.py` : créer un ZIP de sauvegarde privé après collecte.
- `provenance/` : état des empreintes, version, sources et traçabilité.

**Modèle final sur ta machine** : `SILLAGE_M2_V4/v43/runs/v43_dev_001/01_models/modele_v43.joblib`, SHA-256 `5332338396a67789fabc31125d547060b19f403976eb40aae96f277f85653f04`. Il **n'est pas présent** dans ce ZIP, seulement son empreinte et les scripts permettant de le reproduire.

**Données réelles TRAIN/TEST/VALIDATION** : elles ne sont **pas présentes** dans ce dépôt public. L'outil de collecte récupère tes fichiers originaux ; aucune copie factice `demo_...` n'est livrée sous l'étiquette GT150 réel. Les données synthétiques 600 sont accessibles dans **le ZIP complémentaire de données synthétiques**, autorisées pour démonstration et reproduction technique.

## Démarrage rapide Windows / Git Bash

```bash
cd ~/Projects/Givaudan/sillage-ia/M2
py -3.12 -m pip install -r SILLAGE_M2_V4/requirements.txt
py -3.12 tools/verifier_release.py
py -3.12 SILLAGE_M2_V4/v43/tests/test_v43_sanity.py
```

Pour **récupérer depuis ton ancienne installation les vrais fichiers** :

```bash
py -3.12 tools/collecter_artefacts_locaux.py inspect --source ~/Projects/Givaudan/SILLAGE_M2_V4
py -3.12 tools/collecter_artefacts_locaux.py copy --source ~/Projects/Givaudan/SILLAGE_M2_V4 --destination SILLAGE_M2_V4
```

Puis installer les données synthétiques du ZIP complémentaire et, si nécessaire, créer un **nouveau run** :

```bash
py -3.12 SILLAGE_M2_V4/v42/augmentation_indetermine/run_augmentation.py prepare --dataset-id train_ambig_futur_replay_001
py -3.12 SILLAGE_M2_V4/v43/run_v43.py develop --dataset-id train_ambig_futur_replay_001 --run-id v43_retrain_001
py -3.12 SILLAGE_M2_V4/v43/run_v43.py audit-real --run-id v43_retrain_001
```

**Réserve historique 200 : déjà consommée.** Son rejeu est une réplication technique, pas un nouveau test indépendant.

## Résumé des évaluations — données réelles et synthétiques distinguées

| Mesure | Valeur |
|---|---:|
| Évaluation réservée (clairs) | 120 concepts, 60 buzz + 60 tendances |
| Matrice [buzz, tendance] | `[[56,4],[1,59]]` |
| Accuracy | 95,83 % |
| F1 macro | 95,83 % |
| Rappel des tendances | 98,33 % |
| Revues sur cas clairs | 19/120 = 15,83 % |
| 23 vrais TEST | 8 exploitables sous réserve, **accuracy non mesurable** |
| Rappel d'incertitude future indépendant | **non mesurable** sur cette réserve |

**Clarification :** K-Means $K=2$ est entraîné sur **94 concepts GT150 réels** ; des exemples synthétiques servent à entraîner un **détecteur distinct d’incertitude**. Les 23 TEST réels ont fait l’objet d’un audit opérationnel ; la mesure 95,83 % provient du holdout **synthétique** de 120 cas, et non de ce TEST réel.

**Référence antérieure V2** : disponible dans le dépôt historique `example-rag` (branche `docs/roua-data-provenance-2026-12-01`, chemin `sillage-ml/m2_classifier_v2/`). Elle n’est pas encore présente dans `sillage-ia`; voir `historique_codes/` pour les traces V3+.


## Dépôt cible et données réelles

Cette release se publie sous `M2/` dans **`Hetic-Hackathon-Givaudan-2026-Groupe-22/sillage-ia`**, et non dans `example-rag`. **[Guide étape par étape pour ce dépôt](docs/DEPOT_SILLAGE_IA_ET_DONNEES_REELLES.md)**.

Les données réelles **sont bien stockées dans M2 sur le PC** après collecte : `M2/SILLAGE_M2_V4/data/GT150_V32_FIGE/` (sources originales, base maître nettoyée, trois splits et audits) ; les exports TECH plus étendus, lorsqu’ils existent, vont dans `M2/data/collecte_gt150/`. En l’absence de preuve de droits de republication, ces fichiers ne sont pas inclus dans le ZIP Git public et restent ignorés par Git.
