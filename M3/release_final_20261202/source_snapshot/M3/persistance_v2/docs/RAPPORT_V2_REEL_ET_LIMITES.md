# SILLAGE — Module M3 V2 persistance : expérimentation sur GT150 réel

**Date :** 2 décembre 2026
**Statut :** CANDIDAT EXPÉRIMENTAL ; **TEST de 23 concepts non ouvert**.

## Objectif métier

Le module répond au niveau **concept × marché × date de décision** : « le niveau relatif d'intérêt dans les recherches est-il susceptible de se maintenir durant les six prochains mois ? » Il ne prédit **ni ventes, ni succès commercial, ni durée réelle d'une mode alimentaire à l'échelle de plusieurs années**. Le modèle M2 V4.3 est conservé sans réentraînement et utilisé comme filtre complémentaire.

## Provenance réelle, partitions, sans données synthétiques

GT150, janvier 2019 – octobre 2026, 147 concepts, 636 séries concept-pays, 59 784 indices mensuels, source SHA-256 `c52ad6010a4854543a217005af00c1e66829b7e5e776245da76e1fa97d751c13`. TRAIN de 94 concepts, VALIDATION de 30 concepts, TEST de 23 concepts réservé. Pour la persistance, construction de **16 605** fenêtres TRAIN et **744** fenêtres VALIDATION de 24 mois d'historique accompagnées des **six mois d'indices réellement observés** ; toutes les cibles TRAIN sont antérieures ou égales à octobre 2024, toutes les cibles VALIDATION antérieures ou égales à octobre 2025. Les 23 sujets TEST ne sont pas utilisés.

Ces fenêtres partagent souvent des observations : 16 605 fenêtres ne représentent pas 16 605 concepts indépendants. Les séries Google Trends sont normalisées sur leur périmètre d'export, pouvant inclure la période future. La séparation temporelle à elle seule ne supprime pas ce biais.

## Vérité cible de travail — explicitement non validée métier

Définition **fixée pour cet essai** : seuil de maintien = `max(5 points d'indice, 80 % de la médiane des 3 derniers mois)` ; une série est considérée « maintien observé sur six mois » si au moins **4 des 6 mois suivants** dépassent ce seuil **et** au moins l'un des deux derniers mois le dépasse. Les six valeurs futures proviennent **exclusivement des observations GT150 réelles**. Ce sont des **étiquettes quantitatives dérivées**, pas des annotations métier indépendantes. Cette convention permet de tester une capacité mesurable mais ne prouve pas une tendance durable au sens du marché.

**Abstention qualité** : médiane des 6 derniers mois strictement inférieure à 5 ou moins de 4 mois avec indice ≥3 parmi les 12 derniers. 484/744 fenêtres sont éligibles ; 260/744 sont écartées. Parmi les 484 éligibles, 393 maintiens et 91 essoufflements observés. Un modèle disant toujours « oui » obtiendrait **81,20 % d'accuracy**, mais **50 % de balanced accuracy** : ceci motive les métriques équilibrées et les abstentions.

## Optimisation et entraînements réalisés

CNN 1D multirésolution compact (deux convolutions, sortie directe six mois, tête de persistance), entraîné sur le TRAIN réel ; optimisation AdamW + dropout, trois configurations comparées :

- candidat 1 : 12/24 filtres, dropout 0,10, learning rate 0,001 ;
- candidat 2 : 16/32 filtres, dropout 0,20, learning rate 0,001 ;
- **candidat 3 retenu** : 16/32 filtres, dropout 0,20, learning rate 0,0003 ; meilleure époque 19.

Une régression logistique avec neuf caractéristiques observées de la fenêtre a également été entraînée **seulement sur TRAIN réel** comme comparateur. Les scores ne sont **pas calibrés**. Le choix du CNN et de l'époque utilise la VALIDATION : toutes les métriques ci-dessous sont de **développement**, pas de TEST final indépendant.

## Résultats réels VALIDATION

| Méthode | Balanced accuracy | AUC ROC | Accuracy | F1 maintien |
|---|---:|---:|---:|---:|
| Toujours maintien | 0.500 | 0.500 | 0.812 | 0.896 |
| CNN V2 (binaire) | 0.739 | 0.786 | 0.802 | 0.873 |
| Régression logistique | 0.762 | 0.806 | 0.758 | 0.835 |
| Score moyen CNN+logistique | 0.751 | 0.820 | 0.787 | 0.861 |

**Prévisions numériques directes sur six mois :** CNN V2 MAE 7.258 points, contre la moyenne des 3 derniers mois 8.064 points (gain 10.0 %). **Le CNN V1 demeure la source principale pour M+1/M+3/M+6**, car sur les mêmes 744 fenêtres il reste meilleur à ces horizons individuels (voir expériences précédentes). Le CNN V2 sert principalement à fournir une trajectoire mensuelle sur six mois et un second avis de persistance.

### Politique opérationnelle conservatrice

Le modèle n'émet une catégorie automatique que si **CNN et logistique concordent au-dessus du seuil 0,65 ou en dessous du seuil 0,35**, avec un signal de qualité suffisant. Les seuils ont été choisis dans le cadre du développement, pas validés sur un nouveau holdout. M2 V4.3 peut encore imposer une revue d'ambiguïté.

- **239/744** décisions automatiques ; **245/744** revues d'incertitude ; **260/744** abstentions qualité ;
- parmi les **239 décisions**, accuracy observée **88.7 %**, balanced accuracy **84.9 %** ;
- couverture sur signaux qualité acceptables **49.4 %**.

Ce taux de 88,7 % ne doit **pas** être présenté comme la précision commerciale du produit : il est calculé sur un proxy relatif au niveau GT et sur la validation utilisée pour construire la politique d'acceptation. Le taux de couverture est faible et devra être amélioré sans sacrifier la fiabilité.

### Limite critique de la durée exacte

La sortie `predicted_duration_months_censored_at_6` est une **durée exploratoire sur 0 à 6 mois**, dérivée de la trajectoire CNN. Elle ne permet pas de dire « cette mode durera 8 mois » ou « la tendance durera pendant trois ans ». Sur les fenêtres de qualité éligible, la MAE de durée reste proche d'une baseline naïve qui dirait toujours « jusqu'à 6 mois » ; **la durée précise n'est pas encore validée pour une commercialisation**.

## Contrat LLM/RAG

Le script `src/predict_agent.py` émet un JSON explicite : concept, marché, date, dates M+1/M+3/M+6 CNN V1, trajectoire M+1..M+6 exploratoire, décision de persistance, scores **non calibrés**, statut M2, preuve GT observée (source URL, hash, périmètre de normalisation), avertissements. Le LLM est autorisé à reformuler seulement les constats correctement référencés, et doit distinguer observations, prédictions et idées créatives. Une requête RAG sans preuve supplémentaire ne doit jamais inventer un produit, une vente, une propagation entre pays ou une actualité.

## Décision de livraison

**GO pour démonstration expérimentale M1→M2→M3→M5 avec abstentions explicites. NO-GO pour déclarer un niveau de performance certifié, une durée commerciale certaine ou une probabilité calibrée.** Avant diffusion commerciale : test TEST indépendant gelé une seule fois, évaluation prospective sur exports Google Trends à date réelle, revue de la définition métier de persistance, vérification des droits des données, suivi de dérive, sécurité et audit humain.
