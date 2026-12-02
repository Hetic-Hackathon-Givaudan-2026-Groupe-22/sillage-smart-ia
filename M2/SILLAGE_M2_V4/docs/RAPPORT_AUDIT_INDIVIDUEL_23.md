# SILLAGE M2 V4 — audit individuel du lot TEST 23 (diagnostic aveugle)

**Date : 1er décembre 2026.** Analyse réelle des 10 058 observations mensuelles fournies; pas de consultation des prédictions M2, pas de lecture des labels, pas de nouvelle annotation automatique.

## Résultat concret : qualité des données

- 23 concepts, 107 séries pays, 94 mois par série, 10 058 observations. Aucun doublon ni valeur manquante.
- 11 concepts à **signal analysable**, 5 nécessitant une **revue de qualité**, 7 à **bloquer en sortie automatique** selon ces critères de précontrôle proposés (non encore adoptés comme règles de production).
- Les catégories QA ne sont pas des labels `buzz/tendance` et ne mesurent pas le taux de bonnes classifications.

## Analyse individuelle sur les 23 concepts

**Signaux descriptifs et NON validation métier.** Moyennes calculées à l’intérieur de chaque pays, puis résumées par médiane; ne pas interpréter les indices entre pays comme des volumes comparables.

| Concept | Pays | Zéros | Ratio médian 12 derniers / 12 précédents | Marchés en hausse | Marchés en baisse | Décision QA du signal |
|---|---:|---:|---:|---:|---:|---|
| `bergamot` | 5 | 4.3 % | 1.86 | 4 | 0 | SIGNAL_ANALYSABLE |
| `black_bean` | 5 | 7.5 % | 2.06 | 5 | 0 | SIGNAL_ANALYSABLE |
| `blueberry` | 5 | 0.0 % | 1.17 | 2 | 0 | SIGNAL_ANALYSABLE |
| `brownie` | 5 | 0.0 % | 1.19 | 1 | 0 | SIGNAL_ANALYSABLE |
| `bubble_tea` | 4 | 0.0 % | 1.33 | 2 | 0 | SIGNAL_ANALYSABLE |
| `calamansi` | 5 | 16.8 % | 1.03 | 1 | 0 | REVUE_QUALITE |
| `cocoa` | 4 | 7.5 % | 2.34 | 4 | 0 | SIGNAL_ANALYSABLE |
| `coconut` | 5 | 50.4 % | 1.02 | 2 | 0 | REVUE_QUALITE |
| `cookie_dough` | 5 | 4.5 % | 1.56 | 5 | 0 | SIGNAL_ANALYSABLE |
| `creme_brulee` | 5 | 8.1 % | 0.91 | 1 | 0 | REVUE_QUALITE |
| `elderflower` | 5 | 26.4 % | 0.96 | 1 | 0 | REVUE_QUALITE |
| `konjac` | 5 | 5.1 % | 1.33 | 4 | 0 | SIGNAL_ANALYSABLE |
| `miso` | 5 | 0.0 % | 1.35 | 4 | 0 | SIGNAL_ANALYSABLE |
| `oolong_tea` | 5 | 12.8 % | 0.75 | 1 | 0 | BLOQUE_SIGNAL |
| `pistachio_chocolate` | 4 | 54.0 % | 0.69 | 1 | 1 | REVUE_QUALITE |
| `pomegranate` | 5 | 62.5 % | 0.53 | 1 | 0 | BLOQUE_SIGNAL |
| `quinoa` | 4 | 53.2 % | 0.37 | 0 | 2 | BLOQUE_SIGNAL |
| `saffron` | 4 | 97.9 % | 0.09 | 0 | 0 | BLOQUE_SIGNAL |
| `sourdough` | 5 | 0.6 % | 2.32 | 5 | 0 | SIGNAL_ANALYSABLE |
| `taro` | 2 | 95.7 % | 0.24 | 0 | 0 | BLOQUE_SIGNAL |
| `truffle` | 5 | 69.8 % | 0.05 | 0 | 1 | BLOQUE_SIGNAL |
| `wakame` | 5 | 16.6 % | 0.67 | 0 | 0 | BLOQUE_SIGNAL |
| `wasabi` | 5 | 0.0 % | 1.06 | 1 | 0 | SIGNAL_ANALYSABLE |

## Observations notables

- `sourdough` : hausse mesurée dans 5 marchés sur 5 sur les 12 derniers mois comparés aux 12 précédents; très peu de zéros. Preuve externe cohérente : Taste Tomorrow, *Sourdough rises beyond the loaf* (2026) https://www.tastetomorrow.com/inspiration/sourdough-rises-beyond-the-loaf. **Pas encore un label durable indépendant.**
- `pistachio_chocolate` : taux élevé de zéros et évolution inégale selon les marchés; ne pas assimiler le produit à la popularité générale de la pistache. Le phénomène Dubai chocolate a une couverture externe documentée (AP 2025 : https://www.ap.org/news-highlights/spotlights/2025/the-dubai-chocolate-craze-is-now-about-much-more-than-bars/). Il faut dater et vérifier si le libellé de requête correspond exactement au phénomène.
- `quinoa` : les indices TEST déclinent dans plusieurs marchés, **mais une baisse des recherches Google ne prouve pas une contraction du marché**. Le marché de la consommation de quinoa fait l’objet de travaux externes distincts. Il faut une annotation du concept « tendance durable » indépendante du seul volume de recherche.
- `saffron` : 97,9 % de zéros; cela appelle un audit de requête / langue / provenance avant classification exploitable.
- `taro` : seulement JP et KR dans le lot, avec 95,7 % de zéros; exemple de couverture et de langue potentiellement problématiques.

## Risques de qualité à garder pour le produit

1. Les données Google Trends sont des indices normalisés relatifs. Un zéro n’est pas une preuve de demande commerciale inexistante. Sources Google : https://support.google.com/trends/answer/4365533 et https://support.google.com/trends/answer/17309543.
2. Les requêtes en anglais ou ambiguës peuvent mal couvrir un marché non anglophone. Conserver `query_original`, la langue et `normalization_scope_id`, et faire des contrôles de synonymes avant toute affirmation business.
3. Les historiques GT150 ont été renormalisés a posteriori. Nos observations jusqu’en octobre 2026 ne valent pas validation de la capacité à prédire en 2024.
4. Une classe globale par concept peut masquer des marchés où l’intérêt progresse ou décline; ces divergences doivent être visibles dans le RAG et les interfaces.
5. L’absence de référence indépendante interdit de certifier une accuracy sur ce lot, même si tous les tests du programme passent.

## Prochain test : modèle figé (sans réentraînement)

Après installation de `tools/audit_individuel_23.py`, depuis `Givaudan/` :

```bash
py -3.12 SILLAGE_M2_V4/tools/audit_individuel_23.py data
py -3.12 SILLAGE_M2_V4/tools/audit_individuel_23.py stress --run-id essai_001
```

- `data` : audit des 23 cas **sans ouvrir les prédictions** et sans étiquette, sorties sous `SILLAGE_M2_V4/audits_individuels/lot23_qualite_aveugle_v1`.
- `stress` : contrôle que le modèle figé reproduit EXACTEMENT les prédictions archivées; teste l’ordre des lignes, le retrait d’un pays, la variation ±10 % des indices, le retrait des 3 derniers mois; rien ne passe dans `fit()`; écrit dans `audits_individuels/lot23_stress_essai_001_v1`. **Ce dernier test n’est pas un backtest temporel.**
- Ne partager **aucun** fichier `stress` avec les annotateurs. Les annotations A et B doivent rester aveugles, indépendantes et datées.

## Conditions de validation avant commercialisation (proposition à faire approuver)

| Contrôle | Exigence | État à cette date |
|---|---|---|
| Split / provenance / reproductibilité | Aucun chevauchement, SHA connus, prédictions reproduites | Split V4 documenté; reproduction du modèle à contrôler sur poste |
| Qualité entrée | Signal suffisant, requêtes vérifiées, cas faibles non exploités automatiquement | **7 bloqués, 5 à revoir** par contrôle proposé |
| Justesse métier indépendante | Labels aveugles multi-annotateurs + arbitrage, matrice de confusion par classe | **Non mesurée sur 23** |
| Échantillon métier représentatif | Concepts nouveaux, marchés différents, cas difficiles, IC95 | 23 concepts = pilote insuffisant pour certifier la généralisation |
| Robustesse | Sensibilité aux marchés, données bruitées, réordonnement et récence | Stress individuel local à exécuter sur vrai modèle |
| Prévision historique prospectivement simulée | Snapshots Google Trends sans renormalisation future | Non réalisé |
| Intégrité du pipeline & droits | Contrôle de licence d’usage, journal de preuves, supervision en production | À vérifier avant vente |

Le passage en production n’est **pas autorisé automatiquement** par ce document. La politique de blocage par données faibles est une proposition de produit, pas une validation de M2.

## Valeur pour M3, M4, M5 / RAG

Les CSV de diagnostic sont des preuves descriptives réutilisables avec provenance, séparation des marchés, statut `SIGNAL_ANALYSABLE` / `REVUE_QUALITE` / `BLOQUE_SIGNAL`. Ne pas transformer ces diagnostics en labels de vérité. Le RAG devra distinguer données observées, interprétations et décisions algorithmiques.

**Note de méthodologie :** ces règles de QA ont été proposées après examen des 23 séries. Elles ne doivent donc pas être utilisées pour revendiquer une performance indépendante mesurée sur ce même lot; elles sont une proposition de gardes-fous métier à confirmer sur une autre collecte.

## Éléments externes préliminaires — **non étiquetés**

Un index de cinq sources sectorielles et journalistiques a été ajouté à `qa_observations_initiales_20261201/INDEX_SOURCES_EXTERNES_PRELIMINAIRES.csv` (sourdough, pistachio_chocolate, bubble_tea, konjac, oolong_tea). Ce sont des **pistes de preuve**, avec type, date et limites, pas des labels ni une évaluation commerciale indépendante achevée. Les 18 autres concepts n’ont pas encore de source externe consignée dans ce pack. Une revue de provenance et de pertinence par marché reste indispensable.
