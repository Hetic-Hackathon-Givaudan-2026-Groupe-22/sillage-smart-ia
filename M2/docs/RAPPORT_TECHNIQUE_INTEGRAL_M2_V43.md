# SILLAGE — Module M2, dossier technique intégral V4.3

> **Clarification méthodologique — version corrigée du 1er décembre 2026.** M2 V4.3 **a été entraîné à partir des 94 concepts GT150 réels** pour son classificateur K-Means $K=2$. Des **données synthétiques ont été ajoutées intentionnellement** pour superviser le détecteur distinct d'incertitude, notamment 32 cas d'émergence récente à futurs plausibles opposés. Les **23 TEST réels ont bien été audités** (8 sorties exploitables) et 30 labels historiques réels examinés (29/30 accords), mais **la métrique 95,83 % est issue du test synthétique réservé sur 120 cas**. L'accuracy du TEST réel ne peut être quantifiée sans nouveaux labels indépendants. La version académique canonique, prête pour soumission, est `RAPPORT_TECHNIQUE_INTEGRAL_M2_V43.tex` / `.pdf`.


**Version de référence : M2 V4.3 · Gel et évaluation finale du 1er décembre 2026**
**Statut : GO pour intégration expérimentale M2 → M3 ; validation commerciale indépendante NON acquise**
**Périmètre : classification rétrospective buzz / tendance durable, contrôle qualité, incertitude et transmission vers M3, FastAPI et RAG.**

> **À lire avant publication.** Ce document distingue systématiquement observations réelles, labels historiques provisoires, données synthétiques, données de développement et test réservé. Les résultats du test de 120 exemples synthétiques ne sont PAS une mesure de précision sur les tendances alimentaires réelles. Le modèle final entraîné sur le PC de l'équipe ne peut pas être reconstitué à partir du seul SHA-256 ; son fichier `modele_v43.joblib` doit être archivé séparément par l'équipe. Les partitions GT150 réelles doivent être récupérées depuis la machine de travail : les petits fichiers `demo_...` des essais internes ne sont PAS des exports réels.

## Table des matières

1. Décision et synthèse exécutive
2. Objectif produit et rôle des modules
3. Données, provenance, partitions et droits
4. Historique complet V2 → V4.3
5. Architecture et modèle final
6. Caractéristiques, décisions et politiques QA
7. Protocole expérimental et raison de chaque test
8. Résultats définitifs, matrices et courbes
9. Lecture des erreurs individuelles
10. Tests de robustesse, incertitude et limites
11. Réentraînement reproductible et artefacts nécessaires
12. Interface M2 → M3, FastAPI, RAG
13. Projections et plan d'amélioration
14. Checklist de livraison Git et protection des données
15. Glossaire, inventaire et traçabilité

---

## 1. Décision et synthèse exécutive

**Décision en date du 1er décembre 2026 :** conserver **M2 V4.3** comme candidat stable pour l'**intégration expérimentale** de SILLAGE. Ne pas annoncer de précision commerciale « validée sur de vraies tendances » avant obtention de nouvelles références métier indépendantes. La réserve synthétique originale de 200 concepts a été ouverte **une seule fois après gel** ; elle est désormais **consommée** et ne doit pas servir à retoucher V4.3 tout en continuant à être appelée « test indépendant ».

Sur les **120 concepts synthétiques réservés clairement étiquetés** (60 buzz, 60 tendances) :

| Indicateur | Test final V4.3 | Interprétation |
|---|---:|---|
| Accuracy | **115/120 = 95,83 %** | Accord avec étiquettes du générateur synthétique |
| F1 macro | **0,958307** | Atteint l'objectif ≥ 0,95 |
| Rappel des tendances | **59/60 = 98,33 %** | Atteint l'objectif ≥ 0,95 |
| Erreurs buzz→tendance | **4** | Faux positifs de tendance |
| Erreurs tendance→buzz | **1** | Faux négatif de tendance |
| Cas clairs mis en revue/non exploitables | **19/120 = 15,83 %** | Inférieur à la borne 20 % |
| Décisions exploitables sur ces 120 | **101/120** | Couverture sélective 84,17 % |
| Exactitude parmi ces 101 exploitables | **100/101 = 99,01 %** | **Sélective et synthétique seulement** |
| Sorties exploitables malgré QA abstention | **0** | Sécurité interne de la politique |

**Un sixième critère n'est PAS validé par le holdout :** le rappel des véritables incertitudes sur le futur. Les 80 cas synthétiques initialement dits « indéterminés » sont 27 divergences de pays, 26 saisonnalités et 27 signaux faibles : **aucune de ces propriétés n'implique, à elle seule, une incertitude temporelle**. Ils sont conservés comme scénarios de diagnostic et n'entrent pas dans un score indépendant d'ambiguïté.

Sur les **23 concepts GT150 réels TEST**, V4.3 a fourni : **8 sorties exploitables sous réserve**, 8 revues d'ambiguïté, 4 revues qualité, 2 abstentions et 1 revue modèle. **Aucune accuracy réelle** ne peut être calculée sans vérités terrain indépendantes. Sur les **30 labels historiques provisoires**, accord **29/30** : utile comme contrôle de continuité, pas comme validation scientifique finale.

![Matrice de confusion finale](../figures/01_matrice_confusion_120.png)

## 2. Objectif produit et architecture globale

SILLAGE vise à transformer des signaux de recherche alimentaire hétérogènes en décisions **traçables et utiles** :

- **M1** identifie les concepts alimentaires et organise les sources.
- **M2** caractérise la trajectoire observée et classe un concept en **buzz** ou **tendance durable**, tout en portant les limites des données et la qualité de la décision.
- **M3** projette l'évolution future avec un modèle temporel (CNN 1D et fenêtres glissantes sont une piste d'architecture à valider), avec estimations de durée et d'horizon.
- **M4** contextualise les différences par marché et les opportunités locales.
- **M5** et le **RAG** relient affirmations, sources, prédictions et dates.
- Le **backend FastAPI** unifie les sorties destinées au Product.

**Ce que M2 ne fait pas :** il ne prédit pas à lui seul combien de mois durera une tendance, ne détecte pas automatiquement un volume de ventes et ne fournit pas une probabilité métier calibrée. Les indices Google Trends 0–100 sont **relatifs à la requête, à la fenêtre d'export et au périmètre de normalisation** ; on ne les additionne pas comme des ventes entre pays.

**Unité statistique** : le `topic_id` (concept), jamais un mois ou une ligne pays/mois considérée comme exemple d'apprentissage indépendant. La classe M2 actuelle est **globale par concept** ; les écarts entre pays sont fournis comme contexte plutôt que transformés sans justification en plusieurs classes locales.

## 3. Données, provenance et séparation stricte

### 3.1 GT150 et l'histoire des données

Le projet décrit **150 concepts**, dont **147 admis aux contrôles techniques** et **3 exclus** (`cardamom`, `fig`, `pandan`) ; 94 mois de janvier 2019 à octobre 2026, 5 marchés FR/US/JP/KR/AE et **59 784 observations** sur **636 séries concept-pays**. Ces quantités proviennent des manifestes et bilans historiques du projet ; **elles ne sont pas recalculées depuis l'archive Git** car le fichier maître GT150 et les exports bruts ne sont pas dans les pièces actuellement disponibles à la livraison.

**Les trois partitions réelles historiques à récupérer depuis la machine du projet** :

| Part | Concepts | Observations | Labels | Utilisation correcte |
|---|---:|---:|---|---|
| `TRAIN_94_CONCEPTS_SANS_LABEL.csv` | 94 | 38 070 | Non | Apprentissage non supervisé K-Means, diagnostic QA interne |
| `TEST_23_CONCEPTS_SANS_LABEL.csv` | 23 | 10 058 | Non | Audit comportemental ; accuracy impossible sans annotation aveugle |
| `VALIDATION_30_CONCEPTS_LABELS_HISTORIQUES.csv` | 30 | 11 656 | Labels historiques | Accord 29/30 ; référence non indépendante de la conception initiale |
| **Total** | **147** | **59 784** | — | Ensembles disjoints par `topic_id` |

Les trois noms ci-dessus doivent se trouver sous `SILLAGE_M2_V4/data/GT150_V32_FIGE/02_SPLITS/`. Le script de collecte du pack vérifie les **SHA-256 attendus** : il faut comparer l'empreinte de tes vrais fichiers avec le manifeste provenant de **ton** dossier d'origine. Les empreintes de démonstration `demo_...` ne sont pas des références fiables.

### 3.2 Deux ensembles entièrement différents : données réelles et synthétiques

**Données réelles GT150** : signaux de recherche observés, labels indépendants insuffisants. Certaines séries ont des indices faibles ou des mois à zéro, ce qui ne signifie pas automatiquement absence d'intérêt commercial.

**Données synthétiques V1** : **600 concepts fictifs** et **240 828 observations visibles**, avec **30 744 observations supplémentaires de futur simulé**. Séparation fixe :

| Sous-ensemble | Concepts | Classes selon générateur | Rôle |
|---|---:|---|---|
| Développement | 400 | 180 buzz, 180 tendances, 40 anciens `indetermine` | Sélection et optimisation pendant V4-V4.3 |
| Réserve initiale | 200 | 60 buzz, 60 tendances, 80 anciens `indetermine` | Test après gel : **120 labels binaires utilisables**, 80 descriptifs |
| Nouveaux cas d'émergence incertaine | 32 | `indetermine` selon futurs alternatifs | Entraînement du détecteur V4.3, **pas** réserve finale |

Ces 32 cas sont construits avec des historiques de 3/5/8/11 mois récents compatibles avec deux prolongements plausibles, un effondrement et une persistance. Leur label est **synthétique**, non une vérité métier. Les 40 anciens cas indéterminés de DEV et les 80 de la réserve ne doivent pas être recyclés tels quels comme vérités de future incertitude.

### 3.3 Intégrité et non-fuite

- **Zéro recouvrement de concepts** entre TRAIN 94, TEST 23 et historique 30.
- Pendant V4.3, K-Means est ajusté exclusivement sur **TRAIN réel 94** ; le détecteur d'incertitude est entraîné sur les cas synthétiques clairs DEV et sur les 32 scénarios d'émergence incertaine, **avec séparation groupée par concept** lors de la validation interne.
- Le seuil du détecteur a été choisi sur les mêmes prédictions OOF de développement : métrique interne, pas test indépendant.
- La réserve 200 a été ouverte **après le gel du modèle et du code d'évaluation**, sans `fit()` pendant le test final.
- Pour l'interface M3, aucune caractéristique calculée en octobre 2026 ne peut entrer dans une simulation « as-of » en 2024 ou 2025.

### 3.4 Pourquoi ne pas mettre les exports réels sur GitHub public

Le dépôt de l'équipe est **public**. La provenance des recherches, URLs et termes doit rester traçable, mais la **licence de republication des exports Google Trends** et des fichiers originaux de l'équipe n'est pas établie dans les matériaux vérifiés. La release Git contient donc code, synthétique reproductible, analyses agrégées et figures **sans les véritables partitions ni poids réels**. L'outil `tools/collecter_artefacts_locaux.py` permet d'archiver ces derniers **en privé** après contrôle.

## 4. Historique explicite : pourquoi V2 est devenue V4.3

| Version / expérience | Question posée | Méthode | Résultats constatés / limites | Décision |
|---|---|---|---|---|
| **V2, 29 aliments** | Une signature rétrospective est-elle classifiable ? | 7 features, régression logistique, Leave-One-Topic-Out | **27/29**, F1 macro **0,931**, mais labels historiques non indépendants et `oud` exclu | Garder comme première baseline supervisée |
| **V2, 30 provisoires (pistache)** | Comparer des familles ML | Logistic regression / Random Forest / XGBoost, 30 labels | LR **28/30**, RF **29/30**, XGB **27/30** ; la pistache est **provisoire**, normalisation non homogène | RF favori exploratoire, pas validation produit |
| **V3 / V3.1** | Utiliser GT150 non étiqueté sans entraîner sur de faux labels | Features agrégées, clustering K-Means et score temporel pondéré | Contrôle d'accord historique **29/30** selon les essais ; pas d'accuracy réelle indépendante | Définir politique non supervisée |
| **V3.2** | Garantir indépendance de TRAIN/TEST/VALIDATION | Split topic 94/23/30, copies et hash des sources | Zéro topic partagé ; TEST 23 sans labels | Figer les bases |
| **V4 initiale** | Rendre le pipeline rejouable | Architecture vierge `M2V4`, artefacts et commandes `init/train/evaluate/predict` | K=5 initial : **358/360** clairs DEV synth, F1 élevé, mais qualité et incertitude à améliorer | Tester les paramètres et refus |
| **Ablation K × historique** | K=5 et 94 mois sont-ils nécessaires ? | K=2..10 × fenêtres 24/36/48/60/94 mois : **45 combinaisons DEV** | **K=2/94 mois : 360/360** sur clairs DEV, moins de revues que K=5 ; choix sur DEV | Fixer K=2 comme candidat, non comme preuve définitive |
| **V4.1** | Détecter les observations douteuses | ExtraTrees d'ambiguïté sur 400 DEV, seuil interne | OOF anciens labels `indetermine` 38/40 (95 %), mais **définitions discutables** et fort décalage synthétique/réel | Revoir la nature des ambiguïtés |
| **Audit de domaine** | Le détecteur appris sur synthétique généralise-t-il aux GT réels ? | Comparaison distributions TRAIN réel / DEV synth | Amplitude, activité, pics et zéros très différents ; nombreuses revues sur réels | Produire variantes synthétiques atténuées **DEV** |
| **V4.2** | Réduire la différence statistique sans ouvrir le TEST pour optimiser | Adaptation atténuée fondée sur TRAIN réel, CV groupée | Rappel ambiguïtés selon ancienne définition **64/73 = 87,67 %** ; revues 82/710 = 11,55 % | Tester enrichissement ciblé |
| **V4.2 + 32 futurs jumeaux** | Apprendre une incertitude temporelle véritablement motivée | 32 émergences avec futurs opposés, TRAIN détecteur | Politique complète 65/73 (89,04 %), **+1** vs référence ; détecteur seul légèrement moins bon | Effet faible, ne pas accumuler des cas synthétiques au hasard |
| **V4.3** | Ne plus confondre signal faible, saisonnalité, divergence pays et incertitude | K=2 réel conservé ; ExtraTrees, positives = 32 émergences, 40 anciens indéterminés exclus du label ; QA contextualisée | Développement : 32/32 détectés en OOF, faux revues **64/710 = 9,01 %** ; TEST réel **8/23 exploitables** | Geler et évaluer sur la réserve |
| **Holdout final V4.3** | Le candidat gelé respecte-t-il les objectifs hors optimisation ? | 120 cas synthétiques clairs réservés, 80 diagnostics | **115/120**, F1 macro **0,9583**, rappel tendances **0,9833**, revues **15,83 %** ; 6e objectif non évaluable | **GO intégration expérimentale, pas certification commerciale** |

**Avertissement sur les comparaisons** : les tableaux V2, V4 DEV et V4.3 holdout utilisent **des populations, labels et protocoles différents**. Les lignes ci-dessus documentent une **chronologie de décisions**, pas une courbe d'amélioration directement comparable ni un benchmark unique.

**Référence V2 originale conservée dans le dépôt GitHub de l'équipe :** `sillage-ml/m2_classifier_v2/` sur la branche `docs/roua-data-provenance-2026-12-01`. Les documents `README_COMPARAISON_V2.md`, `docs/VALIDATION_ET_LIMITES.md`, `sillage_v2/train.py` et `sillage_v2/features.py` constituent la source de l'historique V2 ; ne pas effacer ce dossier existant lors du dépôt V4.3.

![Jalons non comparables](../figures/05_jalons_non_comparables.png)

## 5. Architecture technique de M2 V4.3

**Entrée** : `topic_id`, `country_iso2`, `period_start` au format mois, `value` indice 0–100, plus provenance (`source`, `source_url`, `query_original`, `normalization_scope_id` si disponibles).

**Prétraitements** : validation dates, suivi des zéros/manquants, retrait des agrégats WORLD et des séries non admissibles, extraction par pays puis agrégation par concept. Le système vérifie notamment un historique exploitable et la cohérence du scope.

**Classificateur binaire** : `StandardScaler` + `KMeans(n_clusters=2, n_init=20, random_state=42)` sur **94 concepts TRAIN réels** et 11 caractéristiques. La classification *buzz/tendance* repose sur une orientation temporelle heuristique qui mélange **80 % score individuel et 20 % contexte du cluster**, au seuil **0,50** pour l'orientation. K-Means n'« apprend » pas des labels de vérité métier pendant son ajustement.

**Détecteur d'incertitude** : `ExtraTreesClassifier(n_estimators=240, max_depth=8, min_samples_leaf=3, class_weight='balanced', random_state=42)` sur des indicateurs de comportement/qualité, positives = émergences synthétiques à futurs alternatifs. Le seuil final V4.3 est **0,125**, **optimisé en développement OOF**. La valeur de risque n'est **pas une probabilité calibrée sur le monde réel**.

**Politique de décision** : séparer les sorties `CLASSIFICATION_EXPLOITABLE_SOUS_RESERVE_VALIDATION_METIER`, `REVUE_AMBIGUITE`, `REVUE_MODELE`, `REVUE_QUALITE` et `ABSTENTION_QUALITE`. Les signaux faibles peuvent déclencher une revue ou une abstention selon des conditions de qualité observables. Une saisonnalité légitime ou des différences de marchés **ne sont pas automatiquement des motifs de refus**.

**Contexte** : attributs `context_saisonnier`, `context_pays_divergents`, profils et motifs QA sont des **indices descriptifs**, pas des vérités de classe ni des labels de risque futur. Les données doivent être consultables depuis Product et RAG.

## 6. Les caractéristiques et règles QA

### 6.1 Les 11 caractéristiques de décision

| Caractéristique | Idée mesurée |
|---|---|
| `med_peak_concentration` | Part de l'activité concentrée autour des principaux pics |
| `med_recent_to_peak` | Niveau récent / maximum historique |
| `med_active_fraction` | Part des mois considérés actifs |
| `med_longest_active_run` | Longueur relative de la plus longue séquence active |
| `med_end_vs_start` | Évolution de la fin de période par rapport au début |
| `med_stability` | Stabilité relative du signal |
| `med_recent_vs_history` | Force récente comparée au niveau historique élevé |
| `med_recent_3_vs_12` | Différence des derniers 3 mois et 12 mois |
| `med_early_to_late` | Contraste périodes anciennes / récentes |
| `med_peak_age_fraction` | Ancienneté du pic dans la fenêtre |
| `med_recent_volatility` | Variabilité récente |

Les 11 colonnes sont utilisées pour l'analyse de structure K=2 ; les poids du score individuel proviennent du code `SILLAGE_M2_V4/src/m2_model.py`. **Ne pas présenter la sortie comme une probabilité**.

### 6.2 Descripteurs complémentaires d'incertitude

Le détecteur utilise 18 indicateurs : pays présents, zéros globaux/récents, amplitude et maximum médians, activité, corrélation à lag 12 après détrend, part de saisonnalité, variations récentes et annuelles, directions ascendantes/descendantes selon les marchés, dispersion géographique, récent/pic et volatilité récente. Liste exécutable de référence : `AMBIGUITY_FEATURES` dans `v41/run_v41.py`.

### 6.3 Règles QA candidates de V4.3

Le code `qa_v43()` met en **abstention** notamment moins de 2 pays admissibles, ou un signal presque entièrement nul associé à un pic faible, ou une étendue presque nulle avec pic faible. Il prévoit une **revue qualité** lorsque moins de 3 pays sont disponibles ou que plusieurs marqueurs de très faible amplitude sont réunis. Ces **seuils sont des candidats techniques à vérifier** et peuvent sous-couvrir des niches réelles à faible volume de recherches ; les changer après le holdout impose une nouvelle version et un nouveau test indépendant.

En particulier, un indice faible et un zéro Google Trends ne sont **pas une mesure de volume de ventes nul**. Les marchés émergents et les requêtes locales nécessitent une expertise sur les mots-clés et la comparabilité des exports.

## 7. Pourquoi chaque test a été réalisé

1. **Tests d'intégrité et de chemins** : vérifier les colonnes, l'existence des fichiers, le non-écrasement et la conformité aux manifestes SHA-256 ; éviter des succès factices sur des exemples de fumée.
2. **Split par topic** : empêcher qu'un même concept fournisse à la fois un historique en apprentissage et une étiquette en test, même dans des pays ou mois distincts.
3. **V2 Leave-One-Topic-Out** : démontrer une première séparabilité sur ~30 cas tout en évitant les fuites triviales ; limitation : labels provisoires et sélections historiques.
4. **V4 DEV 400 scénarios** : éprouver des formes temporelles lisibles et des cas difficiles pour détecter les défaillances avant une réserve finale.
5. **Ablation K × historique** : savoir si les choix K=5/94 mois étaient justifiés ; K=2/94 mois a mieux répondu aux objectifs sur DEV, **pas** à partir de TEST réel.
6. **Perturbations et contrôle QA** : simuler faibles intensités, zéros et changements de pays et regarder si les conclusions restent stables. Cela évalue la **robustesse interne**, pas l'exactitude métier.
7. **CV groupée OOF** : apprendre et mesurer le détecteur sans envoyer des variantes d'un même concept des deux côtés d'un fold. **Le seuil choisi sur OOF rend les performances DEV optimistes**.
8. **Audit du décalage réel/synthétique** : repérer pourquoi un détecteur bon sur les données générées refusait de nombreux cas Google Trends réels.
9. **32 futurs alternatifs** : remplacer de fausses définitions d'ambiguïté par des historiques pour lesquels deux futurs plausibles restent indiscernables à date fixe. Cette approximation demande encore validation métier.
10. **Audit réel 23 + historique 30** : lire les statuts opérationnels sur des concepts du périmètre ; ne pas calculer d'accuracy fictive sur 23 sans labels, ne pas traiter l'accord historique 29/30 comme une validation aveugle.
11. **Gel du modèle + ouverture unique de réserve** : empêcher de choisir le modèle après observation du score final ; publier tous les échecs et limites.
12. **Validation synthétique 120 + diagnostic 80** : mesurer une vraie matrice binaire hors optimisation sur les cas clairement étiquetés ; exclure les 80 labels ambigus dépassés du calcul du rappel d'incertitude.

## 8. Résultats finaux détaillés

### 8.1 Matrice de confusion et métriques par classe

| Classe réelle selon générateur | Prédit buzz | Prédit tendance | Rappel |
|---|---:|---:|---:|
| Buzz (60) | **56** | 4 | 56/60 = **93,33 %** |
| Tendance (60) | 1 | **59** | 59/60 = **98,33 %** |

| Classe | Précision | Rappel | F1 |
|---|---:|---:|---:|
| Buzz | 0,982456 | 0,933333 | 0,957265 |
| Tendance | 0,936508 | 0,983333 | 0,959350 |
| **F1 macro** | — | — | **0,958307** |

Source de calcul : `resultats/final_200/rapport_FINAL_SYNTH_V43.json` et `metriques_par_classe.csv`. Ordre : lignes = référence, colonnes = prédiction, **buzz puis tendance**.

![Performance par famille](../figures/02_accuracy_par_famille.png)

### 8.2 Taux de revue, sélectivité et couverture

Sur les **120 cas synthétiques clairement étiquetés**, 19 retenus, 101 exploitables, avec **une erreur laissée passer**, donc 100/101 corrects parmi les exploitables. Il faut toujours rapporter **accuracy + couverture** ; afficher seulement 99,01 % parmi les exploitables sans dire que 19/120 ont été retenus induirait en erreur.

![Couverture sélective](../figures/03_couverture_reserve_120.png)

Sur **les 23 concepts TEST réels sans labels**, 8 exploitables, 8 revues d'ambiguïté, 4 revues qualité, 2 abstentions, 1 revue modèle ; **8/23 = 34,78 % de couverture des décisions**, et **aucune accuracy mesurable**.

![Statuts sur les 23 TEST réels](../figures/04_statuts_test_reel_23.png)

Sur **TRAIN réel 94**, diagnostique V4.3 : 27 exploitables, 36 revues d'ambiguïté, 16 revues qualité et 15 abstentions. Il s'agit du **TRAIN**, pas d'une validation d'exactitude indépendante. Cela rappelle que la couverture de 84,17 % sur synthétique est bien supérieure à la couverture réellement observée sur GT150 : **le décalage de domaine reste un risque majeur**.

### 8.3 Résultats par scénario de génération

| Famille | Corrects | Accuracy |
|---|---:|---:|
| `buzz_pic_chute` | 20/20 | 100 % |
| `buzz_rebonds_declin` | **16/20** | **80 %** |
| `buzz_repli_lent` | 20/20 | 100 % |
| `tendance_pic_socle` | **19/20** | 95 % |
| `tendance_plateau` | 20/20 | 100 % |
| `tendance_progressive` | 20/20 | 100 % |

**Principal mode de défaillance** : les buzz à rebonds successifs suivis d'un déclin sont assimilés à des tendances durables. Le cas durable avec pic puis socle constitue un autre point de vigilance.

### 8.4 Anciens `indetermine` : 80 diagnostics sans verdict binaire

Ce sous-ensemble décrit **27 divergences géographiques**, **26 signaux saisonniers**, **27 signaux faibles**. Le modèle autorise 54 sorties, en place 18 en revue qualité, 6 en abstention et 2 en revue ambiguïté. Ce sont **des comportements observés** ; il serait injustifié de calculer un rappel « vrais indéterminés » à partir de ces labels.

### 8.5 Précaution sur le test réservé déjà consommé

Les tests finaux ne doivent pas être réutilisés pour régler un seuil ou choisir de nouvelles features et être ensuite présentés comme une nouvelle confirmation indépendante. Toute V4.4 issue de ces observations nécessite **une nouvelle réserve indépendante**, idéalement réelle, horodatée et annotée à l'aveugle.

## 9. Analyse et visualisation des cinq erreurs

| ID | Vrai générateur | Prédit M2 | Famille | Gate | Impact |
|---|---|---|---|---|---|
| `syn_m2v4_000259` | buzz | tendance | rebonds/déclin | `REVUE_MODELE` | Erreur bloquée |
| `syn_m2v4_000320` | tendance | buzz | pic/socle durable | `REVUE_MODELE` | Erreur bloquée |
| `syn_m2v4_000387` | buzz | tendance | rebonds/déclin | `REVUE_QUALITE` | Erreur bloquée |
| `syn_m2v4_000420` | buzz | tendance | rebonds/déclin | `REVUE_QUALITE` | Erreur bloquée |
| `syn_m2v4_000546` | buzz | tendance | rebonds/déclin | **`CLASSIFICATION_EXPLOITABLE_SOUS_RESERVE_VALIDATION_METIER`** | **Erreur non bloquée** |

![Cinq trajectoires d'erreur](../figures/06_courbes_5_erreurs.png)

Les courbes détaillées par marché sont jointes dans `figures/courbe_erreur_*.png`. Les signaux sont **entièrement synthétiques** ; la figure présente les séries pays et parfois une médiane descriptive, **pas une agrégation de volumes réels**.

**Hypothèse d'erreur** : la persistance apparente des rebonds perturbe les indicateurs récents/long terme. Cela doit être **testé** avec de nouvelles données, pas corrigé par une règle bricolée uniquement à partir des 4 exemples du holdout. M3 pourra utilement comparer plusieurs horizons et scénarios, sans se prétendre capable de déduire le futur certain d'un historique ambigu.

## 10. Limites scientifiques, statistiques et produit

### 10.1 Labels et décalage de domaine

- **Vérité terrain insuffisante** : 23 vrais concepts TEST sans annotation métier indépendante ; 30 labels historiques influencés par les choix de features et les itérations.
- **Générateur ≠ monde réel** : des formes synthétiques simples peuvent être plus faciles que les parcours d'ingrédients réels, qui comportent effets de mode, traductions, disponibilité, mentions saisonnières et changements de moteurs.
- **Coverage gap** : V4.3 accepte 8/23 sur vrais TEST contre 101/120 sur synthétique clair ; ne pas masquer cette disparité.
- **Absence de vraie validation de future uncertainty** : 32 positifs de même mécanisme en CV groupée, aucun holdout de familles véritablement inédites et fiables.

### 10.2 Google Trends et fuite temporelle

- Google Trends renormalise les séries **rétrospectivement** sur les fenêtres utilisées ; les indices 0–100 de plusieurs requêtes/séries ne sont pas équivalents à des volumes absolus.
- Une évaluation « historique 2024 » avec exports récupérés en 2026 risque une information issue de la normalisation future ; recréer autant que possible des snapshots **collectés et archivés à la date t**.
- M2 ne peut pas fournir à M3 des caractéristiques « 2019–2026 » pour prétendre prédire depuis 2024. Tout `as_of_month` doit être respecté de bout en bout.

### 10.3 Techniques et gouvernance

- Un score non calibré n'est pas une probabilité métier.
- Les règles de qualité QA sont candidates ; contrôler faux refus / signaux de niche.
- Un classificateur global peut masquer une tendance locale forte ; M4 doit gérer cette échelle, ou M2 évoluer vers un objectif défini par marché.
- Les lignes pays × mois n'augmentent pas artificiellement la taille d'un test indépendant : le véritable N est le nombre de concepts.
- Les poids `joblib` ont des dépendances Python et scikit-learn, les recharger uniquement depuis une source de confiance ; archiver les versions exactes de packages et hashes.
- La release Git seule **ne suffit pas** à un réentraînement réellement identique sans les partitions GT150 locales et le modèle final déjà entraîné pour la reproduction bit à bit ; le pack public est exécutable avec des données autorisées fournies par l'équipe.

## 11. Reproductibilité et réentraînement — procédure complète

### 11.1 Préparer l'environnement (Git Bash, Windows)

Extraire la release Git dans un **nouveau dossier** du dépôt, ne pas écraser le répertoire historique `~/Projects/Givaudan/SILLAGE_M2_V4`. Depuis le répertoire racine de la nouvelle release :

```bash
cd ~/Projects/Givaudan/sillage-ia/M2
py -3.12 -m pip install -r SILLAGE_M2_V4/requirements.txt
py -3.12 SILLAGE_M2_V4/tests/test_smoke.py
py -3.12 SILLAGE_M2_V4/v43/tests/test_v43_sanity.py
```

Les tests de fumée utilisent des valeurs fictives, ne constituent ni un entraînement réel ni une validation métier.

### 11.2 Copier les données réellement requises depuis ton ancienne installation

Si les fichiers existent déjà dans `~/Projects/Givaudan/SILLAGE_M2_V4/` :

```bash
cd ~/Projects/Givaudan/sillage-ia/M2
py -3.12 tools/collecter_artefacts_locaux.py inspect \
  --source ~/Projects/Givaudan/SILLAGE_M2_V4

py -3.12 tools/collecter_artefacts_locaux.py copy \
  --source ~/Projects/Givaudan/SILLAGE_M2_V4 \
  --destination SILLAGE_M2_V4
```

`inspect` doit contrôler **les identifiants réels** et les SHA depuis les manifestes d'origine. `copy` copie uniquement les éléments de données et de provenance autorisés : il refuse les fichiers `demo_...`, n'efface rien et **n'écrase aucun fichier**. La copie du `modele_v43.joblib` est archivée sous `PRIVE_MODELE_V43/` dans la nouvelle release et est bloquée si son SHA ne correspond pas à `533233...`. **Ne pas committer ce répertoire privé**.

**Les archives synthétiques** sont fournies séparément ; les extraire avec leurs chemins dans `SILLAGE_M2_V4/validation_synthetique/jeu_synthetique_600_v1/`. La réserve a déjà été ouverte, aussi son rôle n'est plus d'être un nouveau test vierge.

### 11.3 Regénérer les 32 ambiguïtés depuis les véritables 94 TRAIN

```bash
py -3.12 SILLAGE_M2_V4/v42/augmentation_indetermine/run_augmentation.py \
  prepare --dataset-id train_ambig_futur_replay_001

py -3.12 SILLAGE_M2_V4/v42/augmentation_indetermine/tests/test_aug_data.py
```

Ceci produit une **nouvelle** copie des cas d'émergence à destination de TRAIN détecteur. Les fichiers de la machine historique restent intacts. **Rejouer les données ne garantit pas une empreinte de modèle identique** sans même environnement binaire.

### 11.4 Réentraîner V4.3 depuis zéro (nouveau `run-id`)

```bash
py -3.12 SILLAGE_M2_V4/v43/run_v43.py develop \
  --dataset-id train_ambig_futur_replay_001 --run-id v43_retrain_001

py -3.12 SILLAGE_M2_V4/v43/run_v43.py audit-real --run-id v43_retrain_001
```

**Attention importante** : ne **pas relancer `evaluate` sur la réserve 200** en présentant ce réentraînement comme une nouvelle validation indépendante, puisqu'elle a déjà été utilisée pour juger V4.3. On peut uniquement refaire ce test pour la **réplication technique**, avec une étiquette explicite « replay / holdout consommé ».

### 11.5 Utiliser le modèle final ORIGINAL sans le réentraîner

L'archive publique ne contient pas les poids de l'entraînement historique. Le propriétaire du projet doit récupérer depuis sa machine :

`SILLAGE_M2_V4/v43/runs/v43_dev_001/01_models/modele_v43.joblib`

Le SHA-256 attendu à la date du rapport :

`5332338396a67789fabc31125d547060b19f403976eb40aae96f277f85653f04`

Si le fichier est absent, **il est impossible d'assurer que l'on publie le modèle exact évalué** ; un nouveau modèle entraîné avec le même code est un nouveau modèle, même si les métriques sont proches.

### 11.6 Emplacements et commandes de base

| Objet | Référence |
|---|---|
| Source code V4.3 | `SILLAGE_M2_V4/v43/run_v43.py` |
| Source code V4.2 enrichissement | `SILLAGE_M2_V4/v42/augmentation_indetermine/run_augmentation.py` |
| Source code V4.2 | `SILLAGE_M2_V4/v42/run_v42.py` |
| Source code V4.1 | `SILLAGE_M2_V4/v41/run_v41.py` |
| Modèle K-Means V4 | `SILLAGE_M2_V4/src/m2_model.py` |
| Générateur synthétique | `SILLAGE_M2_V4/validation_synthetique/generator/generer_base_synthetique.py` |
| Test final gelé | `SILLAGE_M2_V4/v43/evaluation_finale/test_final_v43.py` |
| Contrat produit | `SILLAGE_M2_V4/v43/CONTRAT_FASTAPI_M3_RAG.json` |
| Rapports finaux CSV/JSON | `resultats/final_200/` |
| Figure matrices et courbes | `figures/` |
| Rapports archives V2 | dépôt Git existant `sillage-ml/m2_classifier_v2/` |

## 12. Intégration M2 → M3, FastAPI et RAG

**Contrat minimal de sortie** :

```json
{
  "topic_id": "exemple_topic",
  "as_of_month": "2026-10",
  "scope_classification": "global_topic",
  "classification": "tendance",
  "score_orientation_non_calibre": 0.62,
  "qa_signal": "SIGNAL_ANALYSABLE",
  "operational_gate": "CLASSIFICATION_EXPLOITABLE_SOUS_RESERVE_VALIDATION_METIER",
  "profil_temporel": "profil_observe",
  "context_saisonnier": false,
  "context_pays_divergents": true,
  "m2_version": "SILLAGE_M2_V43_K2_94M_FUTURE_UNCERTAINTY",
  "model_sha256": "recupere_du_manifest_local",
  "data_provenance": "source_et_normalization_scope_a_renseigner"
}
```

**Ce JSON est illustratif, non une réponse réellement calculée.** Le contrat exécutable exact est dans `SILLAGE_M2_V4/v43/CONTRAT_FASTAPI_M3_RAG.json`, et ses champs doivent être vérifiés avant intégration.

Règles de Product : afficher explicitement **revue** ou **abstention** ; ne pas dessiner une étiquette certaine si `operational_gate` ne l'autorise pas ; exposer la date des données, l'origine des séries, les marchés couverts et les motifs de contrôle qualité. Un statut « exploitable sous réserve » ne doit jamais être vendu comme une recommandation commerciale prouvée.

Règles pour **M3 CNN 1D / fenêtres glissantes** :

1. Définir dates d'arrêt `as_of_month` et horizons +3/+6/+12 mois avant tout entraînement.
2. Recalculer les 11 features M2 et tous les diagnostics avec les données strictement disponibles jusqu'à cette date.
3. Respecter les groupes `topic_id`, et si nécessaire des splits temporels et marchés séparés ; ne pas mélanger le même sujet aux mêmes dates entre TRAIN/TEST.
4. Comparer **baseline naïve**, **CNN M3 seul**, et **CNN M3 + sorties as-of M2**. Faire aussi une ablation des statuts QA et du contexte géographique.
5. Mesurer MAE/sMAPE/MASE ou une autre métrique pertinente à la cible, courbes par horizon et **durée de persistance réellement observée** ; calibrer les intervalles si le produit veut afficher une incertitude.
6. Définir précisément ce que « survivre » signifie : seuil de maintien, horizon fixé, pays et type de signal. Ne jamais traduire directement l'indice de recherche en chiffre d'affaires.
7. Porter le statut d'abstention et les sources jusqu'à FastAPI/RAG ; une prédiction CNN ne fait pas disparaître l'incertitude sur les observations initiales.

Règles **RAG** : distinguer « observé » / « classifié » / « prédit », citer période/source/version, ne pas générer une justification causale non observée, et conserver les contre-exemples et les révisions d'état.

## 13. Feuille de route pour corriger les limites restantes

**P0 — Avant tout discours de validation commerciale :**

- Établir une définition datée, auditable et acceptée métier de **buzz** et de **tendance durable**, y compris la différence entre simple récurrence saisonnière et intérêt soutenu.
- Faire **annoter à l'aveugle les 23 TEST réels**, idéalement à 2 annotateurs et arbitrage, sans communiquer les sorties de M2 et sans utiliser des labels influencés par nos anciennes expérimentations.
- Mesurer exactitude, matrice réelle, rappel/erreurs par pays et taux de couverture, avec intervalles d'incertitude.
- Collecter des snapshots Google Trends successifs horodatés pour évaluer la fuite due à la normalisation rétrospective.
- Ajouter un holdout de **véritables incertitudes futures**, avec familles de mécanismes et scénarios de génération différents des 32 exemples de TRAIN ; protocoles de plausibilité métier pré-définis.

**P1 — Amélioration technique V4.4 (nouvelle version + nouveau holdout) :**

- Étudier les **buzz à rebonds puis déclin** sur un *nouveau* jeu, sans ajuster directement sur les quatre échecs de la réserve consommée.
- Tester explicitement les fenêtres temporelles, la détection des ruptures, la persistance à +3/+6/+12 et la comparaison à un modèle de survie/transition ; éviter de donner à M2 une tâche qui appartient à M3.
- Réviser les règles QA avec une vérité terrain sur **signaux faibles mais interprétables** : quantifier les faux refus et ne pas optimiser uniquement la couverture.
- Étendre la décision locale avec M4 si l'objectif devient « tendance durable par pays ».
- Tester l'effet de variations de requêtes multilingues, paramètres d'export et bruit d'échantillonnage Google Trends.

**P2 — Produit commercial de bout en bout :**

- Tests d'ablation M3 avec/sans M2, evaluation prospective et monitoring post-déploiement.
- Définir SLA, versionnage, registre de modèle, contrats API, preuve de provenance, audit des performances par marché et alerting dérive.
- Évaluer qualitativement l'utilité des décisions avec des utilisateurs métier et non seulement leur score numérique.
- Déterminer les droits de traitement, conservation et redistribution des données externes.

## 14. Livrable Git : ce qui est public, ce qui reste privé

### 14.1 Publier

Dans le sous-dossier Git **`sillage-ia/M2/`** :

- Toutes les sources Python nécessaires aux versions V4 et V4.3, ainsi que l'historique expérimental V3.x.
- Scripts de vérification, générateur synthétique, tests de fumée, politique QA, contrat M3/FastAPI/RAG.
- Ce dossier technique, la model card, matrices et courbes, résumé des expériences.
- Résultats CSV/JSON issus de **données synthétiques**, manifestes/empreintes et références aux rapports privés sans révéler des exports soumis à des droits incertains.

### 14.2 Ne pas pousser sans vérification juridique et métier

- Exports bruts ou partitions Google Trends issus de sources externes.
- Fichiers confidentiels fournis par des partenaires et recherches non autorisées à redistribution.
- Poids `joblib` entraînés et dossiers locaux `runs/` sans validation sécurité/propriété des artefacts.
- Les 3 partitions de **démonstration** (`demo_...`) qui avaient été créées pour des smoke tests : elles ne sont PAS des données GT150.

### 14.3 Contrôles de publication

```bash
cd ~/Projects/Givaudan/sillage-ia/M2
py -3.12 tools/verifier_release.py

git status --short
git add sillage-ml/m2_final_v43
git diff --cached --stat
# contrôler les fichiers AVANT de committer
```

Les commandes `git add` et `git commit` doivent être lancées **depuis la racine du dépôt** appropriée. Les anciennes branches et fichiers ne doivent pas être écrasés.

## 15. Glossaire et traçabilité

- **OOF** : prédictions hors fold ; utilisées ici pour choisir des paramètres en développement, donc **non finales indépendantes**.
- **Holdout** : ensemble tenu à l'écart de la sélection du candidat jusqu'au gel ; le holdout 200 est désormais **consommé**.
- **QA** : règles de qualité observable, distinctes de la classe buzz/tendance et de l'incertitude intrinsèque du futur.
- **Gate** : autorisation opérationnelle de présenter ou non une classe.
- **Scope de normalisation** : contexte dans lequel Google Trends ramène un signal à 0–100 ; ne définit pas un volume de ventes.
- **As-of** : dernière date réellement disponible pour une décision à une époque donnée.
- **Leakage** : utilisation directe ou indirecte d'information qui n'aurait pas été connue à la date de décision.
- **F1 macro** : moyenne non pondérée des F1 des deux classes.
- **Couverture sélective** : fraction des cas autorisés à recevoir une classification exploitable ; communiquer conjointement leur taux d'erreur.

**Sources exactes incluses :** `resultats/final_200/` (7 fichiers CSV/JSON reçus), `provenance/` (bilan métadonnées et checksums), `SILLAGE_M2_V4/v43/` (code V4.3), `SILLAGE_M2_V4/v42/` et `v41/` (dépendances), `SILLAGE_M2_V4/src/m2_model.py` (classifieur), `SILLAGE_M2_V4/validation_synthetique/` (générateur et exemples), `historique_codes/` (traces V3 et V3.2) et code V2 déjà conservé dans le dépôt de l'équipe.

**Données absentes de l'archive publique et indispensables pour réentraîner sur les vrais signaux :** les 3 partitions GT150 issues du PC, leur manifeste de provenance, le modèle original entraîné et les versions exactes de l'environnement au moment du run. La procédure `tools/collecter_artefacts_locaux.py` les récupère de manière contrôlée sans les ajouter automatiquement à Git.

---

**Décision formelle :** M2 V4.3 a atteint tous les **objectifs effectivement mesurables** de son test réservé synthétique (5/5), et peut être intégré **en mode expérimental** à SILLAGE. Il reste à démontrer **la précision sur vrais concepts, l'incertitude temporelle sur mécanismes indépendants, la robustesse prospective, les droits sur les données et le bénéfice de M2 sur M3** avant d'affirmer la performance du produit global en contexte commercial.
