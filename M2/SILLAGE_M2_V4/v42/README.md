# SILLAGE M2 V4.2 — correction du décalage entre synthétique et réel

**Motif :** le détecteur V4.1 a été ajusté sur 400 scénarios DEV synthétiques à forte amplitude alors que les 94 concepts TRAIN réels sont largement hors distribution. Les données TEST réelles ne doivent PAS devenir un jeu d'optimisation.

## Méthode

1. Vérifier les 94 TRAIN réels et leur séparation des 23 TEST et 30 historiques.
2. **Réentraîner K-Means K=2 sur 94 TRAIN réels uniquement** ; aucune étiquette n'entre dans ce `fit`.
3. Charger les **400 DEV synthétiques uniquement** (pas les 200 réservés). Pour chaque concept DEV, générer une variante atténuée dont l'échelle des indices est tirée des amplitudes observées sur les 94 TRAIN réels. Aucun label ni résultat du TEST réel ne sert à cette adaptation.
4. Ne pas traiter les variantes pratiquement détruites par la censure comme des vérités étiquetées : les exclure de l'apprentissage et en conserver le journal.
5. Entraîner un détecteur ExtraTrees sur scénarios originaux + variantes admissibles. **Validation croisée par groupes `topic_id`** : les variantes d'un même concept ne se retrouvent jamais dans deux folds.
6. Choisir le seuil à partir des OOF *du développement* et enregistrer les résultats séparés des originaux et des variantes atténuées.
7. Mesurer la couverture sur les **94 TRAIN réels** et afficher séparément celle des **23 TEST réels sans labels** pour diagnostic, sans y régler de paramètres.
8. Les 30 références historiques sont un accord historique, pas un test externe indépendant. Ne pas ouvrir les 200 réservés au cours de cette expérience.

## Commande

Depuis `~/Projects/Givaudan` :

```bash
py -3.12 SILLAGE_M2_V4/v42/run_v42.py develop --run-id v42_domain_001
```

Les sorties seront uniquement sous `SILLAGE_M2_V4/v42/runs/v42_domain_001/`. Une seconde exécution avec ce nom échoue au lieu d'écraser les résultats.

## Interprétation et pièges

- La mise à l'échelle synthétique conserve une *forme de scénario*, mais elle ne crée PAS une preuve métier indépendante. Une forte dégradation peut détruire la lisibilité et invalider le label initial ; ces variantes sont exclues.
- Les taux OOF sont utilisés pour choisir le seuil ; ils ne sont **pas un test final indépendant**, même avec des folds groupés.
- Les données réelles disponibles sont peu nombreuses et sans labels de référence indépendants. Une baisse du nombre de revues sur les 23 TEST n'est pas une amélioration démontrée de précision.
- Une faible amplitude ne signifie pas automatiquement une mauvaise qualité ; les règles d'abstention demandent encore une validation métier.
- Les scores synthétiques du détecteur ne sont pas des probabilités calibrées pour le marché.
- Pour la commercialisation, les six critères du projet sont des exigences à démontrer **sur une réserve jamais utilisée pour la sélection**, et une validation indépendante sur vrais concepts reste nécessaire.

## Sortie vers M3

Les sorties doivent préserver `topic_id`, `cutoff`, `classification`, `score_orientation_non_calibre`, `qa_signal`, `operational_gate` et la version du modèle. Toute utilisation de M2 dans les backtests de M3 impose de reconstruire les valeurs « as-of » (aucun indice de 2026 dans une prévision sur 2024).

**Ne lancez pas la réserve 200 ici.** Nous devons d'abord examiner le rapport DEV V4.2 et, si nécessaire, comparer aux objectifs fixés avec une nouvelle réserve indépendante.
