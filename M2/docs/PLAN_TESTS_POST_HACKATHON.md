# Plan de validation post-hackathon — pré-enregistré avant V4.4

**Pas de retouche de V4.3 sur le holdout consommé**. Version suivante : nouveau protocole, nouveau holdout, conservation de toutes les archives.

1. **Labels réels** : définition métier avec date d'alerte / durée de persistance / critères par pays, double annotation aveugle des 23 GT150 TEST, arbitrage et inter-annotateur.
2. **Nouvelle réserve synthétique future réellement indépendante** : mécanismes distincts des 32 « futurs jumeaux » et familles `indetermine` pertinentes, plausibilité documentée avant prédiction. Sorties sur 12 mois réels ou simulés cachés au classifieur.
3. **Précision + couverture** : matrices de confusion complètes sur les cas autorisés et sur tous les cas, taux d'abstention et coûts métiers des erreurs de tendance.
4. **M3 temporel** : `as_of` strict, fenêtres glissantes historiques, comparaison CNN seul, baseline naïve, CNN + M2, ablation statuts QA, métriques par horizon et marchés.
5. **Dérive** : surveillance des distributions Google Trends et de requêtes multilingues, corrélation entre refus et niches émergentes, mise à jour sans contamination du test.
6. **Publication** : registre de modèles, manifeste des données, tests CI, validation juridique des droits sur les sources, documentation de non-garantie commerciale.
