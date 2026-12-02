# SILLAGE — Contrat M1 / M2 / M3 (Phase 1)

## Interactions cibles

1. M1 fournit `topic_id`, `country_iso2`, `event_month`, `is_new_emergence`, source et qualité.
2. GT150 fournit les observations mensuelles `topic_id`, `country_iso2`, `period_start`, `value` et `normalization_scope_id`.
3. M2 V4.3 (inchangé, SHA-256 `5332338396a67789fabc31125d547060b19f403976eb40aae96f277f85653f04`) fournit, **au moment de la décision**, `classification`, `score_orientation_non_calibre`, `risque_ambiguite_synthetique_non_calibre`, `operational_gate`, et indicateurs descriptifs.
4. M3 prédit séparément par concept et pays, horizons M+1, M+3, M+6, avec provenance et intervalle d'incertitude à valider.

## Interdiction de fuite temporelle

**Le modèle V4.3 est déjà entraîné sur des observations allant jusqu'à 2026-10.**
Ses sorties recalculées sur des fenêtres 2024 ou 2025 ne sont PAS des prédictions de modèle strictement *as-of*, même si l'entrée brute est tronquée : les paramètres appris contiennent des informations historiques ultérieures. Aucun join de ces sorties avec des cibles 2024–2026 n'est permis pour affirmer une validation prospective M3+M2.

La phase 1 construit **M3 temporel seul**, avec séparation par concept (TRAIN 94, VAL 30, TEST 23) et par dates de cibles. Le TEST reste fermé jusqu'au gel des choix du modèle. Après une première validation temporelle, un mode inférence opérationnelle pourra enrichir la prédiction courante par M2 V4.3, sans revendication de gain historique causal tant qu'un protocole fiable d'évaluation n'existe pas.

De même, M1 doit être rejoué à date sur le même univers de séries, avec l'historique effectivement disponible à la date voulue; le lot P0 de 4 concepts constitue une preuve de compatibilité, pas une base d'entraînement exhaustive.

## Statut de provenance

- 147 concepts, 636 séries concept/pays, 59 784 indices GT150 TECH_PASS et non validés métier.
- Indices de recherche relatifs (0–100), **ni ventes ni demande absolue**.
- Google Trends `normalization_scope_id` peut porter une fenêtre d'export rétrospective couvrant le futur : **limitation connue même avec split chronologique correct**.
- Les labels historiques buzz/tendance M2 ne sont jamais utilisés pour le forecasting M3 en phase 1.
- Les métriques sur TEST ne doivent être générées qu'après choix et gel du modèle M3.

## Contrat interne des fenêtres

`train_w24.npz` / `validation_w24.npz` : `X` de forme `(N, 1, 24)`, valeurs normalisées par 100, `y` (valeur future /100), `horizons` entiers (1, 3, 6). Les métadonnées associées contiennent `topic_id`, `country_iso2`, `as_of_month`, `target_month`, `horizon_months`, ainsi que les baselines et le scope de normalisation.

Train : topics TRAIN et dates cibles <= 2024-10. Validation : topics VALIDATION, date de décision >= 2024-11 et dates cibles <= 2025-10. Test réservé : topics TEST, décision >= 2025-11, cibles <= 2026-10 (comptage seulement; aucunes valeurs futures exportées).

Pour le CNN, éviter de comparer les niveaux entre pays : chaque série garde son propre scope de normalisation. Ajouter contexte pays et information d'échelle n'implique pas que les 100 soient comparables entre exports.
