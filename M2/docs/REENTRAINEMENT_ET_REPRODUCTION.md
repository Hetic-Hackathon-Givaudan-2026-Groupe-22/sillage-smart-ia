# Guide opérationnel — entraînement, inférence et replay V4.3

## Prérequis

- Git Bash Windows, Python 3.12, `py -3.12` et dépendances `SILLAGE_M2_V4/requirements.txt`.
- Code V4+ V4.1 V4.2 enrichissement V4.3 : **inclus** dans ce pack.
- Les **vraies partitions GT150** 94/23/30 et leur manifeste dans le dossier historique du PC : **non incluses dans le Git public**.
- Les 600 exemples synthétiques : archive complémentaire `SILLAGE_M2_V43_DONNEES_SYNTHETIQUES_600.zip` à extraire dans le dossier de la release.
- Le modèle original V4.3 `joblib` : facultatif pour **réentraîner**, obligatoire pour **rejouer exactement l'instance historique** ; non inclus, à collecter depuis le PC.

## 1) Vérifier le code

```bash
cd ~/Projects/Givaudan/sillage-ia/M2
py -3.12 -m pip install -r SILLAGE_M2_V4/requirements.txt
py -3.12 tools/verifier_release.py
py -3.12 SILLAGE_M2_V4/v43/tests/test_v43_sanity.py
```

## 2) Rapporter les vrais TRAIN/TEST/VALIDATION

```bash
py -3.12 tools/collecter_artefacts_locaux.py inspect --source ~/Projects/Givaudan/SILLAGE_M2_V4
py -3.12 tools/collecter_artefacts_locaux.py copy --source ~/Projects/Givaudan/SILLAGE_M2_V4 --destination SILLAGE_M2_V4
```

Le collecteur refuse des exemples `demo_...`, vérifie effectifs et séparations, contrôle les **SHA du manifeste de la source**, n'écrase aucun fichier. Il copie en privé l'archive complète GT150 (sources originales et manifeste inclus, si présents dans la machine). Si le modèle local a un SHA différent de `533233...`, la commande signale une erreur et n'accepte pas un faux « modèle final ».

## 3) Extraire la synthèse DEV / réserve

Dézipper `SILLAGE_M2_V43_DONNEES_SYNTHETIQUES_600.zip` depuis **la racine de la nouvelle release**. Vérifier que le fichier suivant existe :

`SILLAGE_M2_V4/validation_synthetique/jeu_synthetique_600_v1/data/developpement_400/series_m2_developpement_400.csv`

La réserve 200 y existe pour **réplication technique seulement** : son gel original a été consommé le 1er décembre 2026. **Ne pas réouvrir comme nouveau holdout indépendant.**

## 4) Nouvelle génération de 32 cas TRAIN

```bash
py -3.12 SILLAGE_M2_V4/v42/augmentation_indetermine/run_augmentation.py prepare --dataset-id train_ambig_futur_replay_001
py -3.12 SILLAGE_M2_V4/v42/augmentation_indetermine/tests/test_aug_data.py
```

Le code de génération s'exécute avec les vrais 94 TRAIN et utilise les contrôles historiques. Les fichiers V4.3 originaux ne sont pas remplacés.

## 5) Réentraîner V4.3

```bash
py -3.12 SILLAGE_M2_V4/v43/run_v43.py develop --dataset-id train_ambig_futur_replay_001 --run-id v43_retrain_001
py -3.12 SILLAGE_M2_V4/v43/run_v43.py audit-real --run-id v43_retrain_001
```

Le réentraînement produit un nouveau `joblib`, rapport DEV, CV OOF, statuts TRAIN et audit réel ; il ne garantit **pas** que les poids seront identiques octet par octet au modèle historique (versions de librairies et paramètres d'exécution).

## 6) Inférence sur des séries nouvelles

```bash
py -3.12 SILLAGE_M2_V4/v43/run_v43.py predict --run-id v43_retrain_001 --input CHEMIN_SERIES.csv --out SILLAGE_M2_V4/v43/runs/prediction_externe_001
```

Données d'entrée : `topic_id`, `country_iso2`, `period_start`, `value` 0..100. Chaque `run-id` et sortie doit être **nouveau**. Le modèle n'interprète pas les valeurs comme des ventes.

## 7) Répliquer l'original V4.3 déjà évalué

Collecter depuis le PC :

`SILLAGE_M2_V4/v43/runs/v43_dev_001/01_models/modele_v43.joblib`

Le SHA doit être exactement : `5332338396a67789fabc31125d547060b19f403976eb40aae96f277f85653f04`. La copie doit être issue de la machine historique, **pas** du test fictif de développement d'une autre machine. Pour une sauvegarde privée locale :

```bash
py -3.12 tools/creer_archive_privee.py --out ARCHIVES_PRIVEES/M2_V43_SOURCE_COMPLET_PRIVE.zip
```

## 8) Cas de la réserve 200 et des 23 TEST

- Le script `v43/evaluation_finale/test_final_v43.py` est archivé pour preuve du protocole original. Le rejouer après ouverture du holdout constitue un **replay**, pas un deuxième test inédit.
- Sur les 23 TEST réels sans labels, `audit-real` montre seulement la répartition des décisions ; toute « accuracy 23 » inventée est une erreur méthodologique.
- Les 30 historiques 29/30 ont influencé la conception et ne sont pas une référence externe aveugle.
- Ne pas modifier le modèle ou le seuil de V4.3 puis publier la matrice existante comme résultat indépendant de la version modifiée.
