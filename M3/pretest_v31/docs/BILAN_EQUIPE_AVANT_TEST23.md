# SILLAGE — Bilan V3.1 préalable au gel (02/12/2026)

**Finalité :** le modèle fournit une aide à la décision; il ne décide pas de la durée exacte d'une tendance. Les documents externes récupérés dans la future couche RAG serviront à contextualiser et à étayer les hypothèses, sans remplacer la responsabilité de l'analyste.

## Travaux réalisés

1. **Consolidation de 18 sorties réelles M1/M2/M3** : 7 maintiens relatifs probables, 1 risque d'essoufflement à vérifier, 2 incertitudes, 4 revues M2, 4 abstentions qualité. Aucun réentraînement et aucun TEST23 ouvert. Six alertes de cohérence ont été émises sur quatre lignes pays-concept.
2. **Audit VAL30 (développement, non indépendant)** : 744 fenêtres dont 484 éligibles, 291 décisions orientées, couverture 60,1 % parmi les fenêtres éligibles. Précision des orientations maintien 97,5 %, essoufflement 68,5 % ; AUC 0,8542 et Brier 0,1110 contre le **proxy** de maintien. Bootstrap groupé des essoufflements 52,9 %–83,8 % (descriptif, 500 tirages).
3. **Ablation M2-inspirée, TRAIN94 seulement** : 8 497 fenêtres éligibles, 72 concepts, 4 folds groupés, deux seeds ; +12 caractéristiques calculées à partir des 24 mois strictement passés. Les gains sont modestes et instables : AUC seed 42 : 0,8716 → 0,8772 ; AUC seed 2026 : 0,8762 → 0,8743. Le V3 original reste donc le candidat de référence. **Aucune sortie du modèle M2 gelé n'a été rétroinjectée dans les fenêtres historiques.**
4. **Stress artificiel distinct, synthèse uniquement** : 400 concepts synthétiques M2 en développement, soit 1 722 séries ; 40 scénarios de familles ambiguës. Les 60 séries de « signal faible » ont toutes entraîné l'abstention qualité. En revanche, les ambiguïtés saisonnières et entre pays ne sont que partiellement reconnues : ce n'est pas une preuve de fiabilité. Les labels/futurs synthétiques, les 200 scénarios synthétiques réservés et TEST23 n'ont pas été lus.

## Faiblesses restantes

- Les fausses alertes d'essoufflement restent un risque important : FR 5/9 et JP 10/17 alertes correctes seulement sur le proxy de développement (petits effectifs).
- Les modèles V1/V2 divergent sensiblement sur certaines prévisions M+6 ; l'écart est signalé, sans prétendre qu'un des modèles est nécessairement correct.
- Certains résultats V2 « essoufflement » sont incompatibles avec la trajectoire V2 suivant la règle proxy; ces désaccords sont désormais exposés.
- Les scores ne sont pas calibrés comme probabilités métier ; les indices GT150 sont relatifs et normalisés rétrospectivement.
- Le RAG documentaire et l'intégration API finale ne sont pas encore évalués dans ce pack.

## Décision de travail proposée

**Conserver M3 V3 + contrat V3.1 comme référence actuelle, sans conclure que les nouvelles variables améliorent durablement la prédiction.** Figurer et approuver la politique de validation, puis ouvrir TEST23 une seule fois après le gel. Construire ensuite le RAG à partir de documents réellement récupérés, datés et citables; les suggestions restent soumises à une décision humaine.
