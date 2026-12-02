# Protocole scientifique et décisionnel — avant le TEST23

Version du 02/12/2026, statut **préparation, non autorisation**.

## 1. Ce que l'on mesure

- **Prévision numérique :** indice de recherche Google Trends relatif par couple concept–pays, à M+1/M+3/M+6. La MAE doit être comparée aux baselines saisonnières et naïves par horizon et marché.
- **Prédiction de persistance :** proxy observable (dans les six mois suivants, au moins quatre indices mensuels au-dessus de `max(5, 0.8 × médiane_des_3_derniers_mois)` et au moins un des deux derniers mois également au-dessus). Ce n'est ni une vente, ni une vérité « durabilité commerciale ».
- **Abstention et couverture :** part des séries éligibles qui reçoivent une orientation ; taux des revues par qualité, incertitude et M2.
- **Coût asymétrique des erreurs :** analyser spécifiquement le faux essoufflement (prédire « baisse » alors que l'intérêt se maintient) et les faux maintiens.
- **Aide à la décision :** vérifier qu'une conclusion n'est pas émise sans contexte documentaire et décision humaine.

## 2. Barrières contre les fuites

1. Groupes de TRAIN94, VAL30 et TEST23 strictement disjoints par `topic_id`; ne jamais déplacer un concept à cause de sa performance.
2. Pour une date `as_of`, aucune caractéristique construite à partir de mois ultérieurs ; **ne pas injecter les sorties M2 de 2026 dans des fenêtres historiques 2024**.
3. GT150 est rétrospectivement normalisé. Les indices historiques d'un export actuel ne sont pas un vrai jeu prospectif `as-of`; documenter cette limite même après le TEST.
4. TEST23 : aucune lecture du futur, aucun entraînement, aucune sélection de seuil, aucune correction après observation des résultats. Les 23 concepts sont consommés **une seule fois** par la configuration figée et approuvée.
5. M2 V4.3, CNN V1/V2 et V3 restent inchangés durant l'audit. Tout candidat futur doit recevoir une nouvelle version, un hash distinct et un protocole avant le TEST.
6. Les scénarios M2 synthétiques DEV400 (et les éventuels futurs « fork ») sont des tests de résistance séparés, non des observations réelles ni un substitut à la validation clinique/métier.

## 3. Gel préalable (contrôle à deux personnes)

- [ ] Vérifier les SHA256 source GT150, modèles M2/V1/V2/V3 et manifests, les environnements logiciels et `seed` ; archiver les versions.
- [ ] Établir la définition du proxy, les seuils de la décision, les règles de QA, les alertes de désaccord et la politique d'abstention **sans consulter TEST23**.
- [ ] Choisir explicitement le modèle principal à tester (V3 inchangé, ou V3+proxies après étude supplémentaire TRAIN uniquement). Ne pas appeler un simple changement de variable « M2 appris ».
- [ ] Décrire la qualité et les effectifs par pays et par concept, avec les réserves sur les petits effectifs.
- [ ] Exiger une explication claire des décisions contradictoires. Ne jamais présenter `duration=6` comme la vraie durée.
- [ ] Formaliser des critères d'acceptation métier : erreur numérique tolérée, niveau maximal de faux essoufflements, couverture minimale acceptable, exigences sur les sources documentaires et escalade humaine.
- [ ] Déposer un tag Git de gel, un manifeste signé/validé par l'équipe et le protocole de TEST ; **ne pas déposer des cibles TEST dans un dépôt public**.

## 4. Exécution du TEST final (étape ultérieure, interdite par ce pack)

Une fois le gel approuvé, exécuter un **script final verrouillé distinct** prenant uniquement les 23 concepts réservés, avec des dates `as_of` et fenêtres prédéfinies de manière comparable à la validation (par exemple novembre 2024–septembre 2025, avec cibles à six mois disponibles et verrouillées), produisant les prévisions d'abord, puis calculant les métriques une seule fois après révélation de la cible. Aucun réentraînement ni optimisation sur ces résultats. Prévoir un rapport distinguant :

1. MAE M+1/M+3/M+6 contre baselines et par marché ;
2. AUC, balanced accuracy et confusion matrix du proxy à six mois ;
3. précision / rappel du maintien et de l'essoufflement, en plus de la couverture et des abstentions ;
4. précision de la décision conditionnelle aux gates et sur l'ensemble des séries ;
5. bootstrap par concepts avec intervalles, effectifs et limites ;
6. écarts à la validation de développement, surtout KR/JP ;
7. synthèse des preuves documentaires retrouvées, séparée des prédictions.

L'absence de labels métier vérifiés et la normalisation rétrospective demeurent des limites même en cas de bonnes métriques TEST23.

## 5. Rôles dans la décision finale

**M1** identifie les concepts ; **M2** caractérise buzz/tendance et incertitude ; **M3** projette l'indice de recherche à six mois ; **RAG** retrouve des documents externes vérifiables pour contextualiser ; **humain** décide. Le RAG ne peut pas transformer les scores M3 non calibrés en probabilités de ventes ni en certitudes de durée exacte.
