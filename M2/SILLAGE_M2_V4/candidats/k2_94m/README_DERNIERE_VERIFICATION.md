# SILLAGE M2 V4 — Candidat K=2, historique 94 mois

## Ce que l'on sait

- **TRAIN 94 concepts** : seul jeu utilisé par `StandardScaler` et `KMeans` (aucun label).
- **TEST réel 23 concepts** : hors TRAIN et VALIDATION, mais **sans labels métier indépendants**. Robustesse et qualité seulement.
- **VALIDATION 30 labels historiques** : hors TRAIN, mais étiquettes déjà utilisées au cours de l'historique de conception V2. Accord descriptif, **pas** test extérieur indépendant.
- **DEV synthétique 400** : a servi à la sélection du candidat K=2 parmi 45 réglages. Il ne valide plus sa généralisation.
- **RÉSERVE synthétique 200** : n'a pas été ouverte. Conserver telle quelle jusqu'au gel formel du candidat.

## Étape 1 — Créer le candidat et vérifier 30/23 (aucune réserve lue)

Depuis `~/Projects/Givaudan` :

```bash
py -3.12 SILLAGE_M2_V4/candidats/k2_94m/preparer_candidat_k2.py --run-id candidat_k2_94m_001
```

Il crée `SILLAGE_M2_V4/runs/candidat_k2_94m_001/`. **Ne jamais lancer à nouveau avec le même nom.** Le modèle historique `essai_001` demeure intact.

Lire la matrice de confusion des 30 labels historiques, le statut qualité du TEST 23 et les actions `ABSTENTION_QUALITE`/`REVUE_REQUISE`. Si la performance historique s'effondre ou si la QA est incohérente, **ne pas ouvrir les 200 réservés**.

## Étape 2 — Gel et évaluation finale SYNTHÉTIQUE (une seule fois)

**À lancer uniquement si le candidat et la politique d'abstention sont définitivement figés.** L'évaluateur du jeu synthétique vérifie le SHA-256 du modèle :

```bash
py -3.12 SILLAGE_M2_V4/validation_synthetique/evaluer_m2_v4_synthetique.py freeze --run-id candidat_k2_94m_001
py -3.12 SILLAGE_M2_V4/validation_synthetique/evaluer_m2_v4_synthetique.py evaluate --run-id candidat_k2_94m_001 --split reserve --experiment-id holdout_final_001
```

La réserve contient 120 scénarios buzz/tendance et 80 indéterminés; **mesurer les deux** (classification ET prudence). Si les résultats ne satisfont pas les objectifs, la réserve est consommée : des retouches ultérieures exigeront un autre test final et on ne dira pas que c'est un score indépendant.

## Étape 3 — Pour M3

Le dossier produit un exemple de sortie M2 + QA sur les 23 TEST à la date `2026-10`. **Ne pas réutiliser ces décisions en tant que caractéristiques de M3 pour prédire 2024/2025** : cela injecterait des observations futures. Pour le benchmark historique de M3, calculer les informations M2 « as-of » pour chaque date, avec entraînement/normalisation et historiques admissibles à cette date, ou faire tourner M3 sans les colonnes M2 dans un premier temps.

## Décision de commercialisation

Aucune accuracy réelle indépendante n'est actuellement mesurée. La validation métier sur les 23 réels nécessite des labels externes documentés (un arbitre indépendant, idéalement deux annotateurs), et idéalement une validation prospective sur données disponibles à leur date de décision. Les résultats synthétiques, même parfaits, ne prouvent pas la fiabilité commerciale.
