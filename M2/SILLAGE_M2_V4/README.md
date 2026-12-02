# SILLAGE · M2 V4 — modèle vierge → entraînement → test → validation

Ce dossier regroupe **code, données, entraînements, prédictions et rapports**. Il ne déplace, ne supprime et n'écrase aucun ancien fichier dans `Givaudan/`.

## En deux commandes (dans Git Bash, depuis `~/Projects/Givaudan`)

Après extraction du ZIP, avec le dossier `SILLAGE_M2_V4/` à la racine :

```bash
py -3.12 SILLAGE_M2_V4/run_m2_v4.py init
py -3.12 SILLAGE_M2_V4/run_m2_v4.py all --run-id essai_001
```

La première commande copie **l'intégralité** de `SILLAGE_M2_V32_BASES_FIGEES_GT150_20261201` dans `SILLAGE_M2_V4/data/GT150_V32_FIGE/` et vérifie les SHA-256. Elle ne touche pas à l'ancienne base. Si ce dossier n'existe pas, `init --from-archive CHEMIN` accepte une autre localisation de la même archive. La deuxième commande crée **un modèle neuf**, l'entraîne sur 94 concepts, puis prédit 23 concepts non étiquetés et 30 concepts de validation sans les utiliser pendant l'apprentissage.

Pour séparer les phases :

```bash
py -3.12 SILLAGE_M2_V4/run_m2_v4.py train --run-id essai_002
py -3.12 SILLAGE_M2_V4/run_m2_v4.py evaluate --run-id essai_002
```

**Jamais de remplacement silencieux.** Si `essai_001` existe, donner un nouvel `--run-id` (`essai_002`...). Ne pas supprimer les résultats précédents.

## Plan du dossier

```text
SILLAGE_M2_V4/
├── README.md                      ← démarrer ici
├── requirements.txt               ← dépendances
├── run_m2_v4.py                   ← init, train, evaluate, all, predict
├── src/
│   └── m2_model.py                ← architecture V4 vierge, sans poids entraînés
├── config/
│   └── source_import.json         ← provenance, après init
├── data/
│   └── GT150_V32_FIGE/            ← données intégrales copiées après init
│       ├── 00_SOURCES_ORIGINALES/ ← copies des sources originales
│       ├── 01_BASE_MAITRE/        ← 147 concepts / 59 784 observations
│       ├── 02_SPLITS/             ← train 94, test 23, validation 30
│       └── 03_AUDIT/              ← SHA-256 et contrôles
├── runs/
│   └── essai_001/
│       ├── 01_train/              ← modèle .joblib, features, audit, paramètres
│       ├── 02_test/               ← 23 prédictions, diagnostic SANS accuracy
│       ├── 03_validation/         ← 30 prédictions, métriques, matrice CSV/PNG
│       └── rapport_global.json
└── tests/
    └── test_smoke.py              ← test sur données artificielles (non métier)
```

## Ce qui change / ne change pas

- **Inchangé (politique M2 V3.1/V3.2)** : sept features historiques et quatre dérivées, extraction par pays puis médiane au niveau concept, KMeans `k=2..6` choisi selon la silhouette, `random_state=42`, score individuel 80 % + moyenne du cluster 20 %, décision au seuil 0,50, drapeau d'incertitude.
- **Modifié** : encapsulation dans `M2V4()` non entraîné au départ, copie archivée des données et séparation explicite train/test/validation, manifeste, rapports, matrice, contrat d'inférence.
- **Pas de labels pendant `fit()`** : les labels historiques ne sont consultés qu'après la prédiction de validation. Il n'y a pas de réglage du seuil à partir des 30 labels dans V4.

## Important : statut scientifique des évaluations

- Les **30 labels historiques** (15 buzz, 15 tendance) ont été exclus du fit, mais ont pu guider la conception des heuristiques V3.1 : **ce ne sont PAS des labels entièrement indépendants de l'histoire du projet**. L'accuracy et le F1 sur ces concepts sont des **accords avec un référentiel provisoire**.
- Les **23 concepts TEST** n'ont pas de labels : on peut évaluer leurs distributions et alertes, **pas calculer d'accuracy ou de matrice de confusion correcte** tant que l'on n'a pas de nouveaux labels faits à l'aveugle.
- GT150 est normalisé rétrospectivement : une véritable validation prospective exige des snapshots historiques sans normalisation future.
- `score_orientation_non_calibre` **n'est pas une probabilité**. La cible M2 est globale par concept, pas propre à chaque pays.

Pour réaliser ensuite une **validation étiquetée sur les 23 concepts TEST**, réunir des annotations métier effectuées **sans regarder les prédictions**. Fichier CSV `topic_id,label` avec exactement les 23 `topic_id`, puis :

```bash
py -3.12 SILLAGE_M2_V4/run_m2_v4.py evaluate-external \
  --run-id essai_001 \
  --labels nouvelles_annotations_23.csv \
  --annotation-protocol "Annotateurs aveugles, règles métier datées" \
  --out SILLAGE_M2_V4/runs/essai_001/04_validation_externe
```

Il s'agit d'une nouvelle évaluation, pas d'un réentraînement.

## Inférence sur n'importe quel nouveau fichier compatible

Un CSV peut contenir une ou plusieurs séries temporelles de concepts, avec au minimum ces quatre colonnes :

| Colonne | Attendu |
|---|---|
| `topic_id` | identifiant de concept non vide |
| `country_iso2` | identifiant de pays (pas WORLD) |
| `period_start` | date mensuelle (`YYYY-MM-01`) |
| `value` | indice relatif numérique entre 0 et 100 |

Un pays doit avoir **24 mois consécutifs au minimum** ; chaque concept doit avoir au moins un pays admissible. Les colonnes supplémentaires de provenance sont conservées pour l'entrée, mais ne sont pas nécessaires au calcul des 11 features. Aucune synthèse ou normalisation de scores non comparables n'est inventée.

```bash
py -3.12 SILLAGE_M2_V4/run_m2_v4.py predict \
  --run-id essai_001 \
  --input CHEMIN_VERS_NOUVELLES_SERIES.csv \
  --out SILLAGE_M2_V4/runs/prediction_nouvelle_001
```

Pour comparer au passé, entraîner un **autre modèle historique** sur une fenêtre entraînée exclusivement jusqu'à cette date, ne pas réutiliser celui entraîné jusqu'à 2026-10 pour proclamer un vrai backtest 2024.

## Dépendances

```bash
py -3.12 -m pip install -r SILLAGE_M2_V4/requirements.txt
```

`matplotlib` sert à créer la version PNG de la matrice ; le CSV et le JSON restent disponibles sans lui.

## Vérifier le fonctionnement du programme (données 100 % fictives)

```bash
py -3.12 SILLAGE_M2_V4/tests/test_smoke.py
```

Le test de fumée utilise un répertoire temporaire et ne modifie pas les données réelles.

## Avant une publication GitHub

`data/`, `runs/` et `models/` sont exclus par `.gitignore`, car les données brutes GT150 peuvent être soumises à des contraintes de diffusion. Publier le code et une documentation méthodologique, pas les courbes collectées sans vérifier les droits de réutilisation.
