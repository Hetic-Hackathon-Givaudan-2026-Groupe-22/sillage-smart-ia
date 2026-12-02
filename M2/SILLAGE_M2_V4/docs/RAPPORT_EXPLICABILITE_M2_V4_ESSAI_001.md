# SILLAGE — M2 V4 | Rapport d'observations, d'explicabilité et de validation

**Version :** `essai_001` — état au 1er décembre 2026
**Décision :** fonctionnalité technique confirmée ; **validation indépendante métier en attente**.
**Destination conseillée :** `SILLAGE_M2_V4/docs/RAPPORT_EXPLICABILITE_M2_V4_ESSAI_001.md`.

## 1. Objectif et nature du modèle

M2 classe les **concepts alimentaires** (un résultat global par `topic_id`) en `buzz` et `tendance`, avec un indice d'orientation non calibré et une alerte `A_REVOIR`. Il **n'est pas un modèle supervisé** de classification : la partie apprise est le `StandardScaler` et le `KMeans` ; le passage vers les deux classes est assuré par une **règle heuristique fixe**. Il ne prévoit ni les ventes ni la durée future de popularité.

### Schéma du traitement

1. **Entrée** : séries mensuelles avec `topic_id`, `country_iso2`, `period_start`, `value` ; `value` est un indice relatif (0–100).
2. **Validation** : dates mensuelles, doublons, nombres finis, valeurs entre 0 et 100, exclusion éventuelle des séries trop courtes ou discontinues ; minimum 24 mois consécutifs par pays.
3. **Caractéristiques** : 11 mesures temporelles par pays, puis médiane des pays au niveau du concept.
4. **Entraînement** sur 94 concepts TRAIN uniquement : standardisation, choix de K-Means avec silhouette entre 2 et 6 clusters admissibles (au moins deux concepts par cluster), calcul de la moyenne des scores individuels de chaque cluster.
5. **Inférence** : score individuel + contribution du cluster appris sur TRAIN, seuil binaire 0,5, drapeau d'incertitude.

### Pourquoi une décision est prise

Les six composantes *directes* du score individuel sont :

| Signal | Poids | Lecture métier prudente |
|---|---:|---|
| Part des mois actifs (indice ≥ 10) | 35 % | L'intérêt a-t-il existé régulièrement ? |
| Intérêt récent comparé au maximum historique | 27 % | L'intérêt récent est-il encore proche des pics ? |
| Absence de concentration sur les six mois les plus forts | 14 % | L'attention est-elle répartie plutôt que concentrée ? |
| Stabilité temporelle | 10 % | La série est-elle peu volatile au regard de son niveau moyen ? |
| Évolution des trois derniers mois relativement aux douze derniers | 8 % | Accélération ou recul immédiat ? |
| Intérêt récent relativement à l'historique | 6 % | L'intérêt récent se maintient-il face aux niveaux historiques ? |

Chaque terme est ramené dans `[0,1]` suivant le code source. Le **score final** est : `0.80 × score_individuel + 0.20 × score_moyen_du_cluster`. Une valeur ≥ 0,50 donne `tendance`, sinon `buzz`. Le score **n'est ni une probabilité ni une confiance calibrée**. Les cinq autres variables contribuent au clustering, mais pas directement à la formule du score individuel.

`A_REVOIR` est déclenché si `|score−0.5| < 0.10`, ou si la séparation avec le second cluster est faible (`margin < 0.08`), ou si un seul pays est disponible. Cette règle ne détecte pas toutes les erreurs : le cas historique `dubai_chocolate` en est un exemple.

## 2. Qualité observée des données TEST

Données effectivement inspectées : `series_test_sans_predictions.csv`, `index_concepts_sans_predictions.csv` et `rapport_generation_courbes.json`, tous fournis pour la campagne d'annotation aveugle.

| Contrôle | Constat |
|---|---|
| Concepts TEST | 23 |
| Séries concept–pays | 107 |
| Observation mensuelle | 10 058 lignes |
| Fenêtre temporelle | 2019-01 à 2026-10, soit 94 mois par série |
| Marchés | AE, FR, JP, KR, US |
| Couverture géographique | 17 concepts avec 5 pays, 5 avec 4 pays, 1 avec 2 pays (`taro`) |
| Valeurs manquantes | 0 |
| Doublons (`topic_id`, `country_iso2`, mois) | 0 |
| Valeurs nulles de l'indice | 2 320 / 10 058, soit 23,07 % |
| Graphiques | 23 générés selon le rapport de génération |

**Interprétation :** le jeu TEST est structurellement propre et permet des calculs reproductibles. En revanche, cela ne garantit ni la pertinence des requêtes Google Trends, ni l'exactitude du sens des zéros, ni l'indépendance de la normalisation. Les indices de requêtes/pays distincts ne doivent pas être traités comme des volumes comparables.

### Deux exemples descriptifs (PAS des labels)

Les observations indiquent que, pour `sourdough`, la **médiane des moyennes des douze premiers mois** sur cinq pays est de **8,08**, contre **65,42** pour les douze derniers mois. Pour `quinoa`, la médiane sur quatre pays passe de **9,79** à **2,58**. Ces statistiques illustrent comment le modèle perçoit des évolutions différentes ; elles **ne justifient pas à elles seules** les étiquettes `buzz` ou `tendance`. Les conclusions doivent également tenir compte de la chronologie des pics, des marchés et de la provenance.

La médiane des agrégats par pays ne signifie pas que les niveaux Google Trends de pays distincts sont directement comparables : c'est une synthèse du signal, pas une mesure globale de demande.

## 3. Résultats disponibles : que pouvons-nous affirmer ?

| Épreuve | Résultat | Valeur probante |
|---|---|---|
| TRAIN | 94 concepts ; K-Means à 5 groupes | Entraînement exécuté ; **aucun label consulté** dans le `fit()` |
| TEST non étiqueté | 23 concepts : 11 `buzz`, 12 `tendance`, 7 `A_REVOIR` | Vérifie que le modèle produit des sorties sur des concepts réservés ; **pas une accuracy** |
| Référence historique | 29/30 accords ; accuracy 96,67 %, F1 macro ≈ 0,9666 | Accord élevé avec un référentiel provisoire **ayant pu influencer la conception** des règles |
| Matrice historique (vrai × prédit) | `[[15,0],[1,14]]` dans l'ordre `buzz,tendance` | Un désaccord ; le cas `dubai_chocolate` n'a pas été signalé `A_REVOIR` |
| Validation indépendante des 23 | **Non disponible** : annotations A et B encore vierges dans les documents inspectés | **Impossible d'évaluer la précision réelle aujourd'hui** |

Le score de 96,67 % ne doit **pas** être présenté comme un test externe définitif. Une classification stable et un bon résultat sur 30 labels historiquement utilisés pour développer la logique ne suffisent pas à prouver la généralisation.

## 4. Faiblesses et risques observés

1. **Heuristique, pas apprentissage supervisé du sens des classes.** Le K-Means regroupe les comportements ; les poids 35/27/14/10/8/6, le mélange 80/20 et le seuil 0,50 restent fixés par conception. Les clusters ne sont pas des classes `buzz/tendance` apprises.
2. **Décisions incertaines.** 7 des 23 concepts TEST (30,4 %) sont `A_REVOIR`. La règle d'alerte a aussi laissé passer au moins une discordance historique non signalée.
3. **Faible activité et indices nuls.** Un signal faible ou peu visible n'est pas nécessairement un « buzz ». Notre classification binaire actuelle peut confondre faiblesse de signal et caractère éphémère.
4. **Une classe globale par concept.** Les médianes des pays peuvent masquer des différences importantes entre FR, US, JP, KR et AE. Un phénomène local peut diverger du profil global.
5. **Normalisation rétrospective.** Les valeurs Google Trends extraites rétrospectivement peuvent dépendre de la fenêtre d'extraction, ce qui limite la rigueur d'une simulation de prédiction ancienne sans données archivées telles que vues à la date en question.
6. **Pas de validation prospective.** La décision fondée sur l'historique allant jusqu'en octobre 2026 ne démontre pas une capacité à anticiper ce qui se passera en 2027.

## 5. Protocole pour déclarer V4 validé ou non

1. **Geler `essai_001` et ses fichiers de prédictions** ; conserver empreintes des artefacts et des sources.
2. **Finaliser les annotations A et B** des 23 concepts, sans voir le résultat du modèle ; autoriser `indetermine` et documenter les preuves externes datées.
3. **Mesurer la concordance entre annotateurs** (taux brut et, si pertinent, kappa de Cohen) avant l'arbitrage des désaccords.
4. **Évaluer une seule fois** les prédictions gelées contre le jeu de référence finalisé, avec matrice de confusion, précision/rappel par classe, F1 macro, taux d'erreurs `A_REVOIR` vs non signalées, couverture et intervalle d'incertitude lié au petit effectif. Ne pas retoucher les poids après observation de ce test.
5. **Comparer à des baselines simples** fixées à l'avance (par exemple une règle basée sur l'activité récente), et refaire des tests sur dates historiques **sans fuite temporelle**.
6. **Décider suivant des critères préétablis** : qualité des annotations, rappel des tendances, taux de faux buzz, fiabilité des alertes et résultats par marché. Si les critères ne sont pas atteints, ouvrir une **nouvelle version V4.1** avec un nouveau jeu de test final indépendant ; ne pas réutiliser les mêmes 23 pour ajuster et certifier.

## 6. Pour le RAG M5 : explicabilité traçable

Une explication RAG pertinente doit distinguer : **(a)** l'observation (`topic_id`, pays, dates, indices, graphique, source), **(b)** les features calculées à la date de décision, **(c)** la décision M2, version, score *non calibré*, statut et limite, **(d)** les preuves métier externes datées. Le RAG peut **restituer** une explication et citer ses données ; il ne doit ni inventer des sources ni convertir le score en probabilité. Les observations TEST peuvent être indexées plus tard, mais **ne doivent pas servir à influencer les annotations aveugles en cours**.

---
**Statut formel :** M2 V4 `essai_001` = `TECHNIQUEMENT_OPERATIONNEL / VALIDATION_EXTERNE_EN_ATTENTE`. Ce rapport n'altère aucun fichier d'entraînement ou de résultats et ne révèle aucune prédiction individuelle du TEST.
