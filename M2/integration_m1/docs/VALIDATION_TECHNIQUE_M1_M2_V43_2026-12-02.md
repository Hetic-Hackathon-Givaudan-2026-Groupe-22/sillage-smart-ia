# SILLAGE — Rapport de validation technique M1 → M2 V4.3

**Date :** 2 décembre 2026
**Statut :** `VALIDATION_TECHNIQUE_M1_M2_SANS_FIT` — **réussite du test de raccordement ciblé**
**Périmètre :** lot historique P0 de détections Google Trends M1 (4 concepts).
**Nature de la preuve :** résultats console transmis à l'issue de l'exécution locale ; pas d'accuracy réelle mesurable.

## 1. Objet
Vérifier que des alertes réelles de M1 peuvent être associées à des historiques mensuels GT150, puis évaluées par le modèle **M2 V4.3 gelé**, sans entraînement ni réajustement des seuils. **Il ne s'agit pas d'une validation de la justesse métier des étiquettes.**

## 2. Périmètre et méthode
- Lot M1 : 4 signaux historiques Google Trends non synthétiques (`m1_p0_4_signaux_reels_extrait.csv`), représentant les dernières alertes de 4 concepts du lot P0. La sortie M1 complète n'a pas été testée.
- Correspondance des colonnes M1 `ingredient`, `country`, `date` vers les identifiants `topic_id`, `country_iso2`, `event_date` ; une date de dernière alerte est retenue par concept.
- Les séries GT150 des marchés disponibles pour chaque concept sont tronquées à la date M1 correspondante.
- Inférence via les objets `classifier`, `ambiguity_detector` et `ambiguity_threshold` déjà enregistrés dans `modele_v43.joblib`, **sans appel à `fit`**.
- Contrôles : empreinte du modèle avant chargement, jointure M1/GT150, couverture et dates d'entrée, statuts opérationnels.

## 3. Résultats effectivement observés

| Indicateur | Valeur |
|---|---:|
| Concepts signalés par M1 | **4** |
| Concepts présents dans GT150 | **4 / 4 (100 %)** |
| Concepts traités par M2 | **4 / 4 (100 %)** |
| Classifications exploitables sous réserve de validation métier | **2 / 4 (50 %)** |
| Décisions `REVUE_AMBIGUITE` | **2 / 4 (50 %)** |
| Réentraînement ou refit | **Non** (`no_refit=true`) |
| Observations GT150 postérieures à la date M1 dans l'entrée construite | **0** |
| Accuracy sur concepts réels | **Non disponible** (`null`) |

Ces 2 revues d'ambiguïté ne constituent pas des erreurs de classification établies. La répartition des statuts *par concept* n'est pas affirmée ici, faute de CSV individuel fourni dans la sortie console.

## 4. Traçabilité des artefacts

| Élément | SHA-256 constaté |
|---|---|
| Modèle M2 V4.3 | `5332338396a67789fabc31125d547060b19f403976eb40aae96f277f85653f04` |
| Extraction M1 utilisée | `93c4ede307eeb7496cfe0284be215e3379460c0bcac4800a8a705e7eb88cc425` |
| Série réelle GT150 | `c52ad6010a4854543a217005af00c1e66829b7e5e776245da76e1fa97d751c13` |

Le hash modèle correspond à celui de la livraison gelée `v43_dev_001` et atteste que l'artefact attendu a été chargé, sous réserve de la fiabilité du journal d'exécution local.

## 5. Limites de l'interprétation
1. **Seulement 4 concepts :** ce test valide le raccordement sur le lot choisi, pas le pipeline M1 complet sur 147 concepts.
2. **Pas de labels métier indépendants :** impossible d'établir précision, rappel ou F1 réels de M2 sur les détections M1.
3. **Modèle entraîné sur GT150 jusqu'à octobre 2026 :** les tests sur dates M1 antérieures ne sont pas un vrai backtest prospectif, même si les lignes d'entrée ont été tronquées.
4. **Normalisation Google Trends potentiellement rétrospective :** les indices eux-mêmes peuvent refléter une période d'export étendue.
5. **Statut expérimental :** `CLASSIFICATION_EXPLOITABLE_SOUS_RESERVE_VALIDATION_METIER` n'est pas une certification commerciale.

## 6. Reproduction
Depuis Git Bash à la racine du dépôt :

```bash
cd ~/Projects/Givaudan/sillage-ia
py -3.12 M2/integration_m1/valider_m1_m2.py --run-id m1_p0_001
```

Le script refuse d'écraser un run existant : employer un identifiant nouveau pour rejouer. Il nécessite le GT150 réel, le modèle V4.3 et les dépendances M2 du dépôt. Les sorties détaillées sont générées localement dans `M2/integration_m1/runs/<run-id>/`.

## 7. Décision et passage à M3
**GO pour l'intégration technique ciblée M1 → M2**, sans toucher à M2 V4.3. **Pas de conclusion de performance prédictive métier** et pas de qualification prospective de l'ensemble de la chaîne. Pour M3, utiliser les séries GT150 et les sorties M2 contextualisées, en maintenant un contrôle strict des dates et une comparaison **M3 seul vs M3 + M2**. Les sorties `REVUE_AMBIGUITE` doivent être conservées comme telles et non forcées en décisions fiables.

**Source de méthode :** `M2/integration_m1/valider_m1_m2.py` ; sortie console `m1_p0_001` du 02/12/2026 ; documentation Git `M2/SILLAGE_M2_V4/v43/CONTRAT_FASTAPI_M3_RAG.json`.
