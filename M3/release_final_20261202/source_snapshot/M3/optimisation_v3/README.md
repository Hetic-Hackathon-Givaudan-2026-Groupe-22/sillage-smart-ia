# SILLAGE M3 — Optimisation V3, données réelles exclusivement

**Statut :** candidat expérimental, jamais présenté comme modèle commercial validé.
**Nouveauté :** modèle de persistance sur 6 mois par Gradient Boosting, sélectionné sur le TRAIN GT150 réel uniquement, avec validation croisée groupée par concept (`topic_id`), deux répartitions, seuils d'abstention et étude de sensibilité. Modèles M1/M2 et CNN V1/V2 **inchangés**.

## Méthode et frontières de données

- GT150 : 147 concepts, 636 séries, 59 784 indices mensuels, janvier 2019 – octobre 2026.
- TRAIN : 94 concepts, 16 605 fenêtres de 24 mois disposant de 6 observations futures réelles ; seulement **8 497 fenêtres** de qualité admissible issues de **72 concepts** servent à entraîner ce classifieur.
- VALIDATION de développement : 30 concepts, 744 fenêtres ; 484 de qualité admissible. **Cette validation avait déjà été exploitée dans V1/V2 : elle n'est pas indépendante.**
- TEST : 23 concepts, **non ouvert**. Aucun fichier TEST n'est chargé par les scripts V3.
- Aucun exemple synthétique pour l'entraînement, la sélection ou l'évaluation.

**Cible statistique**, pas un label métier : indice des 6 mois futurs supérieur ou égal à `max(5, 0.8 × médiane_des_3_derniers_mois)` au moins 4 mois sur 6, dont au moins un des deux derniers mois. Une persistance à 6 mois ne signifie pas « succès commercial garanti » ni « durée exacte ».

## Résultat expérimental V3

Le classifieur retenu sur TRAIN est `HGB_15`, parmi cinq configurations testées avec deux schémas de validation croisée groupée par concept à quatre plis. Les seuils de décision sont sélectionnés uniquement sur les prédictions OOF du TRAIN, mais **ces seuils restent optimisés sur ces OOF et leurs performances OOF sont optimistes**.

| Indicateur sur VALIDATION déjà explorée | V2 | V3 candidat |
|:--|--:|--:|
| Décisions automatiques | 239 / 484 | 291 / 484 |
| Couverture | 49,38 % | 60,12 % |
| Exactitude parmi décisions automatiques | 88,70 % | 92,10 % |
| Balanced accuracy sur les décisions automatiques | 84,94 % | 89,60 % |

**Ne pas masquer la principale faiblesse :** parmi 54 prédictions « essoufflement » acceptées en validation, seulement 37 correspondaient au proxy réel (précision **68,5 %**). La précision du « maintien » est **97,5 %** (231/237). L'agent V3 émet donc **`RISQUE_ESSOUFFLEMENT_A_VERIFIER`**, et jamais une conclusion négative définitive.

**Par pays, la qualité est inégale** : l'AUC est 0,779 en Corée (KR), 0,827 au Japon, contre 0,928 aux États-Unis. Les réponses incertaines doivent rester incertaines.

**Bootstrap groupé par concept :** différence de couverture V3−V2 de +10,74 points (IC descriptif 95 % : environ +0,9 à +22,6 points) ; différence d'exactitude de +3,39 points (IC : −0,82 à +7,17 points). Cette dernière amélioration **n'est pas démontrée statistiquement** et aucune de ces mesures n'est un test final indépendant.

## 1. Utiliser le candidat entraîné (Windows Git Bash)

Extraire ce dossier `M3/optimisation_v3/` dans la racine `sillage-ia`, puis :

```bash
cd ~/Projects/Givaudan/sillage-ia
py -3.12 -m pip install -r M3/optimisation_v3/requirements.txt
py -3.12 -m pytest M3/optimisation_v3/tests/test_reel_v3.py -q
```

L'artefact existant `pretrained/real_train94_oof_v3/modele_v3.joblib` est entraîné sous `scikit-learn 1.8.0`. Ne charger que le fichier connu et vérifié par SHA-256 ; s'il y a incompatibilité de version, réentraîner localement comme indiqué ci-dessous.

## 2. Réentraîner V3 sans toucher aux modèles précédents

```bash
py -3.12 M3/optimisation_v3/src/optimiser_v3.py \
  --out M3/optimisation_v3/runs/retrain_reel_001
```

Le script lit `M3/runs/phase1_gt150_w24_001`, refuse d'écraser un run et vérifie que le TEST est resté fermé. Le modèle a été conçu pour être reproduit, mais de légères variations sont possibles selon les versions de bibliothèques et l'environnement matériel.

## 3. Enrichir les résultats V2 pour l'agent RAG

D'abord, créer les sorties existantes de M3 V2 si elles ne sont pas déjà là :

```bash
py -3.12 M3/persistance_v2/src/predict_agent.py \
  --as-of 2026-10 \
  --out M3/runs/agent_persistence_v2_oct2026_001
```

Puis produire un **nouvel** enrichissement V3, sans changer l'original V2 :

```bash
py -3.12 M3/optimisation_v3/src/enrichir_agent_v3.py \
  --out M3/runs/agent_persistence_v3_oct2026_001
```

Outputs : `agent_payloads_enrichis_v3.json`, `agent_summary_enrichi_v3.csv`, `run_manifest.json`. En cas de modèle incompatible avec la version locale de scikit-learn, utiliser `--model .../retrain_reel_001/modele_v3.joblib --report .../retrain_reel_001/rapport_v3.json`.

La classification globale M2 peut être différente de la persistance locale M3 sur 6 mois : les deux champs sont conservés sans forcer une réconciliation artificielle.

## 4. Restant avant une diffusion commerciale

1. Gel du modèle et du seuil V3 ; ensuite **un seul** test final indépendant sur les 23 concepts TEST, sans choix de paramètres après consultation.
2. Calibration des scores par concept et par marché, contrôle des mauvaises performances KR et JP ; vrais nouveaux exports Google Trends datés pour résoudre la normalisation rétrospective.
3. Validation métier des labels « tendance durable », distinction claire avec le proxy de maintien 6 mois, contrôle des dérives de sources.
4. Tests de bout en bout, provenance et sûreté du RAG/LLM (injonctions, preuves, abstentions, aucun lien ou volume de ventes inventé).
5. Revue des conditions de redistribution des données, sécurité API, versionnement, monitoring et procédure de mise à jour.

La priorité commerciale n'est pas d'augmenter artificiellement l'accuracy : elle est de produire **des signaux interprétables, vérifiables et de reconnaître les situations où aucune conclusion n'est justifiée**.
