# SILLAGE IA — dépôt officiel et import des données M2 réelles

**Cible :** `Hetic-Hackathon-Givaudan-2026-Groupe-22/sillage-ia`, module racine `M2/`. Repo public (consulté le 1er déc. 2026). **GitHub `ROUA27` possède seulement `pull:true`, `push:false` sur sa connexion actuelle** ; il faudra pousser depuis Git Bash avec un acteur autorisé.

## A. État de la livraison

Le code V4.3, les scripts d'entraînement et d'évaluation, les rapports historiques, les courbes et la matrice finale sont dans `M2`. Les vrais fichiers GT150 et `modele_v43.joblib` ne se trouvent **pas** dans l'archive Git, faute d'accès aux fichiers de ton disque. Ils seront importés depuis l'installation originale après vérification des empreintes.

## B. Organisation attendue sur le disque local (dans le clone)

```text
sillage-ia/
├── README.md                         # README de l'équipe, conservé
├── .gitignore                        # celui de l'équipe, conservé
└── M2/
    ├── README.md
    ├── docs/                         # rapports, modèle, protocole, limites
    ├── figures/                      # matrices, exemples et erreurs
    ├── resultats/final_200/          # évaluation gelée synthétique
    ├── historique_codes/             # V3, V3.1, V3.2
    ├── tools/                        # collecte, vérification, archivage
    ├── data/
    │   └── collecte_gt150/           # provenance TECH : copie des exports, privée
    └── SILLAGE_M2_V4/
        ├── data/GT150_V32_FIGE/      # VRAIE BASE REELLE, PRIVEE
        │   ├── 00_SOURCES_ORIGINALES/
        │   ├── 01_BASE_MAITRE/        # 147 concepts, 59 784 observations
        │   ├── 02_SPLITS/
        │   │   ├── TRAIN_94_CONCEPTS_SANS_LABEL.csv
        │   │   ├── TEST_23_CONCEPTS_SANS_LABEL.csv
        │   │   └── VALIDATION_30_CONCEPTS_LABELS_HISTORIQUES.csv
        │   └── 03_AUDIT/             # manifeste et empreintes SHA-256
        ├── v43/runs/v43_dev_001/     # modèle final, privé
        ├── v43/run_v43.py
        ├── v42/, v41/, src/, tests/
        └── validation_synthetique/
            └── jeu_synthetique_600_v1/data/  # DEV400/reserve200, séparés
```

## C. Cloner le repo et décompresser la release

Git Bash, dans `~/Projects/Givaudan` :

```bash
cd ~/Projects/Givaudan
# Uniquement si aucun dossier sillage-ia n'existe deja :
git clone https://github.com/Hetic-Hackathon-Givaudan-2026-Groupe-22/sillage-ia.git
cd sillage-ia
git status
git switch -c feat/m2-v43-release
# EXTRAIRE LE ZIP SILLAGE_M2_V43_SILLAGE_IA_READY.zip ICI. Il contient M2/
py -3.12 M2/tools/verifier_release.py
```

> Si `sillage-ia` existe déjà, ne répète pas `clone`, entre dans ce dossier puis crée une nouvelle branche si approprié. Aucune commande ne doit supprimer ou écraser ton historique original.

## D. Importer les vrais GT150 préparés (sources, nettoyés, TRAIN/TEST/VALIDATION)

L'installation historique sur ton PC était sous :

`~/Projects/Givaudan/SILLAGE_M2_V4`

D'abord :

```bash
cd ~/Projects/Givaudan/sillage-ia
py -3.12 M2/tools/collecter_artefacts_locaux.py inspect --source ~/Projects/Givaudan/SILLAGE_M2_V4
```

Le script doit confirmer : TRAIN=94/38070 lignes ; TEST=23/10058 ; VALIDATION=30/11656, soit 147 concepts et 59784 observations. Il vérifie le manifeste SHA-256 et les séparations par `topic_id`, et refuse les données `demo_` ou synthétiques. Le modèle original doit avoir SHA256 `5332338396a67789fabc31125d547060b19f403976eb40aae96f277f85653f04`.

Si conforme :

```bash
py -3.12 M2/tools/collecter_artefacts_locaux.py copy \
  --source ~/Projects/Givaudan/SILLAGE_M2_V4 \
  --destination M2/SILLAGE_M2_V4
```

Cela dépose les données dans **M2**, en recopiant les sources originales, la base maître, les 3 splits et leur manifeste ; puis le run V4.3 original si disponible. **Aucune modification de la source. Aucun écrasement.**

Si le fichier `data/GT150_V32_FIGE/03_AUDIT/MANIFEST_SHA256.json` manque dans l'ancienne installation, il faut d'abord regarder si l'archive `SILLAGE_M2_V32_BASES_FIGEES_GT150_20261201` existe ; le script V4 historique accepte `init --from-archive`. Ne régénère pas les splits avec un autre seed ou à partir de nouvelles sources : leurs identifiants doivent être identiques à ceux des runs V4.3.

## E. Importer l'archive GT150 collectée et techniquement nettoyée en amont

La source originale était :

`~/Projects/Givaudan/SILLAGE_GT150_TECH_RELEASES/GT150_TECH_20261201T115640Z`

Commencer par inspecter le rapport et les fichiers disponibles :

```bash
py -3.12 M2/tools/copier_collecte_gt150.py inspect \
  --source-release ~/Projects/Givaudan/SILLAGE_GT150_TECH_RELEASES/GT150_TECH_20261201T115640Z
```

Si la liste est cohérente, copier sans écraser :

```bash
py -3.12 M2/tools/copier_collecte_gt150.py copy \
  --source-release ~/Projects/Givaudan/SILLAGE_GT150_TECH_RELEASES/GT150_TECH_20261201T115640Z \
  --destination M2/data/collecte_gt150/GT150_TECH_20261201T115640Z
```

Cela archive les fichiers présents de la release TECH (CSV/JSON/TXT/MD) sans les altérer. Ces exports peuvent représenter une collecte technique et non une vérité métier indépendante. Les fichiers réellement disponibles varient selon le PC et les droits des sources.

## F. Vérifier la copie, les splits et le gitignore

```bash
py -3.12 M2/tools/collecter_artefacts_locaux.py inspect --source M2/SILLAGE_M2_V4
py -3.12 M2/tools/verifier_depot_git.py
git check-ignore -v M2/SILLAGE_M2_V4/data/GT150_V32_FIGE/02_SPLITS/TRAIN_94_CONCEPTS_SANS_LABEL.csv
```

`git check-ignore` doit afficher une règle de `M2/.gitignore` ou de son sous-dossier. La dernière vérification `inspect` n'est pas obligatoire si l'outil signale un autre emplacement de manifeste ; le `copy` lui-même recalcule et compare toutes les empreintes.

## G. Publier le code et les preuves, pas les exports réels sans droits

```bash
git add M2
py -3.12 M2/tools/verifier_depot_git.py
git diff --cached --stat
git diff --cached --name-only
git commit -m "feat(m2): version finale V4.3, rapports et reproductibilite"
git push -u origin feat/m2-v43-release
```

L’administrateur de l’organisation peut accorder Write si le push est refusé pour permission. Créer une PR de la branche vers `main` après la revue d'équipe. Les résultats des 200 scénarios synthétiques sont des métriques expérimentales, pas une accuracy commerciale sur les 23 vrais TEST sans labels.

## H. Et si l'équipe veut absolument publier les CSV ?

Avant tout dépôt, il faut **d'abord valider la licence/autorisation de redistribution** des exports et des informations dérivées, les conditions Google Trends applicables, et les accords avec les partenaires. En l’absence d’accord, garder les CSV dans `M2` localement mais hors Git, avec manifestes de provenance partageables et une archive privée. Une fois les autorisations formalisées, organiser un dépôt de données autorisé (éventuellement Git LFS/DVC ou espace privé) et une PR dédiée ; **ne pas forcer le suivi des CSV dans la release de code**.

## I. Rejouer M2 V4.3

```bash
cd ~/Projects/Givaudan/sillage-ia/M2
py -3.12 -m pip install -r SILLAGE_M2_V4/requirements.txt
py -3.12 SILLAGE_M2_V4/v43/tests/test_v43_sanity.py
# Le modèle original est dans SILLAGE_M2_V4/v43/runs/v43_dev_001/01_models
# Autre run pour un réentraînement, sans écrasement :
py -3.12 SILLAGE_M2_V4/v43/run_v43.py develop --run-id v43_retrain_001
```

La commande de réentraînement exige aussi les DEV synthétiques et l'augmentation d’ambiguïtés. Installer l'archive complémentaire synthétique dans `M2` en suivant `docs/REENTRAINEMENT_ET_REPRODUCTION.md`.

## J. Limites documentées

GT150 : index 0–100 relatif, 5 pays (FR/US/JP/KR/AE) sans volume de vente ; normalisation sur fenêtre complète 2019–2026 ; 23 TEST sans labels indépendants ; 30 historiques étiquetés provisoirement ; F1=0,9583 sur 120 **synthétiques** réservés après gel, pas sur vrais concepts ; 80 anciens « indéterminés » non valides comme vérités temporelles indépendantes. Les prédictions M3 futures doivent exploiter les sorties M2 recalculées **as-of** pour éviter toute fuite.
