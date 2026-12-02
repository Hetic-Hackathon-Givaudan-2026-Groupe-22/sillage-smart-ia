# MODEL CARD — SILLAGE M2 V4.3 (expérimental)

**Tâche :** classer un concept alimentaire selon sa **trajectoire historique observée** en « buzz » ou « tendance durable », fournir le contexte temporel et une décision opérationnelle de qualité/fiabilité. **Pas** une prévision de durée ni une probabilité de succès commercial.

**Unité d'apprentissage réelle :** 94 `topic_id` sans labels pour `StandardScaler + KMeans(k=2, n_init=20, random_state=42)`, sur 11 features médianes par sujet. Orientation de classe par score temporel non calibré. **Unité de scoring :** concept global, pas pays.

**Fiabilité :** ExtraTrees (`n_estimators=240`, profondeur max 8, min feuille 3, balanced, seed 42). Apprentissage sur cas clairs DEV synthétiques originaux et atténués + 32 émergences à futurs alternatifs. 40 anciens `indetermine` DEV exclus comme vérités de l'incertitude. Seuil 0,125 ajusté en validation croisée groupée interne.

**Jeux et labels :** TRAIN réel 94 non étiqueté ; TEST réel 23 non étiqueté ; 30 labels historiques provisoires ; DEV 400 synthétique ; 32 nouveaux scénarios synthétiques ; réserve 200 (120 clairs, 80 anciens indéterminés non utilisables comme vérité future).

**Performances finales réservées** : F1 macro 0,958307 ; accuracy 115/120 ; rappel tendance 59/60 ; couverture 101/120 ; sélectif correct 100/101 ; cinq erreurs dont quatre sur `buzz_rebonds_declin`. Un seul cas incorrect a été présenté comme exploitable.

**Observations GT150** : sur TEST 23, huit décisions exploitables, aucune accuracy faute de labels. Accord avec 30 historiques : 29/30, pas un benchmark indépendant.

**Groupes et contrôles** : aucune fuite `topic_id` entre 94/23/30 ; CV par groupe pour variantes synthétiques ; modèles et source gelés avant réserve ; ne pas utiliser la réserve consommée pour une nouvelle prétention d'indépendance.

**Usage prévu** : intégration expérimentale M2 → M3 / FastAPI / RAG, audit expert, démonstration reproductible des scénarios synthétiques.

**Usages non justifiés** : annoncer une accuracy commerciale de 95,83 %, appeler les scores des probabilités, supposer que le CNN M3 corrige automatiquement les erreurs, comparer les indices de plusieurs pays comme chiffres d'affaires, réutiliser les données de 2026 dans des scénarios `as_of` 2024.

**Risques prioritaires** : absence de références métier réellement indépendantes, générateur synthétique simplifié et décalage de domaine, normalisation rétrospective Google Trends, 32 incertitudes de même mécanisme, QA faibles signaux, biais global/local.

**Modèle exact** : non livré publiquement ; SHA-256 attendu `5332338396a67789fabc31125d547060b19f403976eb40aae96f277f85653f04` ; fichier local original à récupérer depuis `v43_dev_001/01_models/modele_v43.joblib`.

**Décision :** GO intégration expérimentale, **NO GO** certification commerciale de la précision réelle.
