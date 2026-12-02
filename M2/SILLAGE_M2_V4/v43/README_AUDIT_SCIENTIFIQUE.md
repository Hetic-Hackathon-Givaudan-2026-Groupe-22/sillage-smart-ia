# Note de décision — protocole V4.3 (non validé en production)

## Qu'est-ce qui change ?

1. On cesse de définir `indetermine` à partir de *saisonnalité*, *divergences entre pays* ou *simple faible amplitude*.
2. Pour l'apprentissage du risque d'indécision, les 32 scénarios TRAIN à futurs alternatifs sont la seule famille positive; les 360 buzz/tendances DEV originales et leurs variantes atténuées non effacées sont la référence « claire ».
3. Les 40 `indetermine` DEV anciens sont conservés comme scénarios de stress exploratoires, mais exclus de la supervision et du choix du seuil. Cela conserve toute la collecte antérieure sans reprendre leurs labels comme vérités.
4. Les contrôles qualité de V4.3 restent des règles **candidates**, qui devront être testées sur des exemples réellement non informatifs (et pas simplement sur l'absence de labels).
5. K-Means K=2 et les 11 features sont inchangés. Nouvelle instance réentraînée sur les mêmes 94 TRAIN réels.

## Risques à documenter

- Deux prolongements opposés d'un même historique ne démontrent pas à eux seuls une ambiguïté métier : presque tout historique peut être prolongé de plusieurs façons. Il faut vérifier que les deux trajectoires restent **plausibles** et pertinentes économiquement.
- 32 positifs de la même famille de générateur ne prouvent pas la généralisation à de nouvelles ambiguïtés.
- La validation croisée groupée empêche les variantes identiques d'un concept de passer entre TRAIN et validation des folds, mais **le seuil est choisi sur les mêmes scores OOF**. Le rapport reste une métrique de développement.
- La partie DEMO compare le classifieur à des labels synthétiques, qui ne remplacent pas une vérité terrain métier indépendante.
- Les anciens 200 scénarios réservés contiennent 80 `indetermine` de nature discutée ; les considérer directement comme vérité de validation de l'ambiguïté serait méthodologiquement incorrect. Les 120 clairs peuvent servir à un test synthétique de classification si le protocole est figé.
- Le filtrage de temps glissant de M3 CNN ne transforme pas les sorties incertaines de M2 en vérité ; comparer les performances de M3 seul et enrichi M2 sans fuite temporelle.

## Critères de développement

- F1 macro sur scénarios synthétiques clairs ≥ 0,95.
- Rappel des tendances sur scénarios synthétiques clairs ≥ 0,95.
- Rappel sur 32 vrais exemples **synthétiques** d'incertitude future ≥ 0,80 en OOF DEV.
- Taux de revue des exemples synthétiques clairs ≤ 0,20 en OOF DEV.
- Aucune classification 'exploitable' quand les contrôles QA déclarent `ABSTENTION_QUALITE`.
- Pas de `topic_id` commun entre 94 TRAIN / 23 TEST / 30 références historiques.

### Décision

Les six critères DEV peuvent indiquer « prêt pour test hors développement », **pas** « fiabilité commerciale prouvée ». Les 23 vrais concepts TEST ne portent pas encore de labels indépendants; les références historiques 30 ont déjà influencé la conception. Il faut publier ces limites dans le dossier produit.
