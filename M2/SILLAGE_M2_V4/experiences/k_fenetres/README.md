# SILLAGE M2 V4 — comparaison K-Means / fenêtre historique

## Hypothèses

**K-Means** : K = nombre de clusters, pas nombre de voisins (ce dernier concept relève de KNN). La fenêtre de recherche **temporelle** est testée séparément.

Test : K=2..10 × fenêtre d'historique 24,36,48,60,94 mois (45 candidats). Chaque candidate est entièrement réentraînée sur **94 concepts TRAIN réels** uniquement ; les 400 cas de **développement synthétique** servent à des diagnostics exploratoires. Les 200 cas de réserve et les 30 labels historiques ne sont jamais ouverts. Le modèle `essai_001` est préservé.

## Installation

Décompresser l'archive dans le dossier `~/Projects/Givaudan/` en conservant l'arborescence. N'ajouter que `SILLAGE_M2_V4/experiences/k_fenetres` ; ne pas remplacer `src/` ni les données.

## Exécution

```bash
cd ~/Projects/Givaudan
py -3.12 SILLAGE_M2_V4/experiences/k_fenetres/comparer_k_fenetres.py --experiment-id ablation_001
```

Il est possible de faire plus court :

```bash
py -3.12 SILLAGE_M2_V4/experiences/k_fenetres/comparer_k_fenetres.py --k 3,4,5,6,7 --windows 36,60,94 --experiment-id ablation_courte_001
```

Les résultats sont enregistrés dans `SILLAGE_M2_V4/experiences/k_fenetres/results/<experiment-id>/` sans écrasement.

- `comparaison_complete.csv` : accuracy/F1 synthétiques, faux négatifs, faux positifs, taux d'alertes sur cas clairs et rappel des ambiguïtés.
- `changements_par_combinaison.csv` : changements vs candidat référence K=5, 94 mois, s'il a été exécuté.
- `protocole.json` : sources, empreintes et configuration.

## Lecture : ne pas se tromper de cible

La métrique la plus préoccupante dans le premier test de développement est le rappel des `indetermine` : 3/40 seulement, malgré une accuracy de classification 99,44 % sur les 360 étiquetés. Les statuts de fiabilité doivent être évalués séparément du choix buzz/tendance.

Attention : tronquer l'historique à 24/36/48/60 mois change toutes les caractéristiques, y compris les moyennes et la concentration de pics ; il ne s'agit pas d'une simple extension du K-Means. Les choix fondés sur cette base de développement doivent être testés à l'extérieur ; le split synthétique réservé reste un **test synthétique**, jamais un substitut à une validation métier réelle.

Ce script n'optimise **pas** les poids 80/20 ou le seuil 0,5. Pour tester une fenêtre récente de 6/12/18 mois sans tronquer l'historique, il faudra une ablation distincte sur des caractéristiques de courte durée.
