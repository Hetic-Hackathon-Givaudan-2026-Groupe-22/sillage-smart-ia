# SILLAGE M2 — Ajout TRAIN d'ambiguïtés par futurs indiscernables

**Version additive :** aucun ancien fichier n'est supprimé, déplacé ou modifié. Ce dossier complète `SILLAGE_M2_V4/v42` et les bases V3.2/V4 existantes. Il ne faut **pas** le substituer aux jeux TEST ou VALIDATION.

## Pourquoi cette nouvelle famille est différente

Les familles indéterminées du générateur de validation initial sont :
- `ambig_saisonnier` (saisonnalité),
- `ambig_divergence_pays` (géographies opposées),
- `ambig_signal_faible` (faibles indices).

**Nouvelle famille TRAIN :** `futur_non_identifiable_prefixe_emergent`.
Chaque concept possède **un seul historique observé de 94 mois**, avec une émergence dans les 3, 5, 8 ou 11 derniers mois. Il existe **deux prolongements simulés sur 12 mois, contradictoires mais compatibles avec cet historique identique** : l'un chute, l'autre se maintient. Seul l'historique observé va dans les entrées du modèle. La présence de deux futurs possibles justifie `indetermine` au cutoff ; la saisonnalité et les différences de pays ne définissent plus l'ambiguïté.

IDs distincts (`syn_train_futurefork_...`) et générateur indépendant (graine `274182`). Le script contrôle **le code source du générateur historique et les familles DEV**, sans ouvrir la réserve. Il garantit l'absence de recouvrement exact d'identifiants ou de familles avec la validation V1, **pas** l'absence de similarité statistique possible entre deux séries ni la validité métier réelle.

## Préparer les données (une seule fois)

Depuis `~/Projects/Givaudan` :

```bash
py -3.12 SILLAGE_M2_V4/v42/augmentation_indetermine/run_augmentation.py prepare --dataset-id train_ambig_futur_v1
py -3.12 SILLAGE_M2_V4/v42/augmentation_indetermine/tests/test_aug_data.py
```

Création du nouveau dossier `SILLAGE_M2_V4/v42/augmentation_indetermine/datasets/train_ambig_futur_v1/` :

- `synthetic_ambiguities_train_only.csv` : 32 × 4 pays × 94 mois = **12 032** lignes synthétiques, `is_synthetic=True`
- `labels_ambiguite_train_only.csv` : labels `indetermine`, stockés **à part** de l'entrée du modèle
- `futurs_contrefactuels_AUDIT_SEULEMENT.csv` : **3 072** lignes alternatives de futur, **jamais** utilisées par le modèle
- `VUE_TRAIN_REEL_94_PLUS_SYNTH_32.csv` : copie additive de **38 070** lignes réelles du TRAIN historique + **12 032** synthétiques, soit **50 102** lignes dont **75,99 % réelles** ; cette vue ne contient aucune colonne de label
- `manifest_aug_train.json` : tailles, hachages SHA-256, source, versions, familles et contrôles

Les 23 concepts TEST et les 30 références historiques ne sont **pas modifiés**. Les **200 réservés ne sont jamais ouverts**. Tout dossier ou `run-id` existant provoque un refus d'écrasement.

## Réentraîner et comparer (sans toucher à V4.1 ou V4.2)

```bash
py -3.12 SILLAGE_M2_V4/v42/augmentation_indetermine/run_augmentation.py develop --dataset-id train_ambig_futur_v1 --run-id v42_aug_001
```

**Deux entraînements distincts :**

1. **Classification :** `StandardScaler + KMeans K=2` sur les **94 concepts réels TRAIN uniquement**, sans étiquette. La nouvelle vue combinée n'est **pas** passée dans `fit()` de K-Means : cela évite qu'un scénario artificiel déforme ses groupes réels.
2. **Fiabilité :** ExtraTrees entraîné sur les **400 concepts synthétiques DEV**, leurs variantes atténuées (comme V4.2), **plus les 32 nouveaux concepts synthétiques TRAIN**. Il apprend à reconnaître la **non-identifiabilité d'un futur émergent** en plus des autres cas d'ambiguïté. Les exemples positifs sont encore synthétiques, même si les lignes de la vue commune sont majoritairement réelles.

Comparaison **référence (sans les 32) / enrichi (avec les 32)** sur exactement les mêmes cinq folds groupés par `topic_id`, où toutes les variantes du même concept sont maintenues dans le même pli. Le seuil est choisi uniquement sur les sorties OOF des scénarios DEV ; les nouvelles 32 ambiguïtés sont dans le TRAIN des folds, pas dans leur validation. Ce n'est **pas** une validation finale indépendante.

Résultats sauvegardés dans `v42/augmentation_indetermine/runs/v42_aug_001/` : modèle `.joblib`, comparaison OOF et couverture diagnostique sur les 94 TRAIN réels. Aucun des 23 TEST réels n'est utilisé pour optimiser la politique ; aucune ancienne métrique n'est modifiée.

## Inférence sur CSV conforme

```bash
py -3.12 SILLAGE_M2_V4/v42/augmentation_indetermine/run_augmentation.py predict \
  --run-id v42_aug_001 \
  --input NOUVELLES_SERIES.csv \
  --out SILLAGE_M2_V4/v42/augmentation_indetermine/predictions/nouveau_lot_001
```

Colonnes attendues : `topic_id`, `country_iso2`, `period_start`, `value` (0..100). L'inférence refuse les données marquées synthétiques pour la partie opérationnelle et garde un statut `ABSTENTION_QUALITE` si l'historique est inadmissible. Le score n'est **pas** une probabilité calibrée sur des données alimentaires réelles.

## Critère de décision

Comparer `rapport_entraînement_aug.json` et `02_comparaison_dev_OOF/detail_comparaison_meme_folds.csv`. Nous n'adoptons la correction que si elle augmente la détection des ambiguïtés sans revue excessive des cas clairs. Ne pas utiliser les TEST réels / les 30 labels historiques pour régler les seuils. Ne pas ouvrir les 200 synthétiques réservés avant de figer un protocole de test final indépendant et de traiter la pertinence métier de leurs labels `indetermine` historiques.

**La base est une expérience de développement contrôlée, pas une preuve de performance commerciale.**
