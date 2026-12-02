# SILLAGE — M3, préparation de l'évaluation finale (V3.1)

**Objet.** Consolider les décisions V1/V2/V3/M2 pour le RAG, auditer les risques,
comparer des caractéristiques de type M2 **calculées sur le passé**, puis préparer
le gel avant le TEST23. Cette livraison n'ouvre pas le TEST23, ne réentraîne
aucun modèle déployé et n'introduit aucune donnée synthétique dans M3.

## Principe produit

M3 prédit l'évolution *relative des recherches Google* et fournit un signal de
maintien/essoufflement **à un horizon de six mois**. Ce n'est pas une prédiction
de la durée réelle de vie d'un produit ou d'une tendance commerciale. Le RAG
récupérera et citera séparément des sources documentaires datées; aucun document
n'est injecté ou simulé dans ce pack. Les décisions de stratégie et d'innovation
restent humaines, même lorsqu'un résultat paraît robuste.

`agent_decision_support_v31.json` a **une seule** propriété `decision_final` à
utiliser pour la formulation principale, plus `model_history` pour l'audit et
`warnings` pour les désaccords. `human_decision_required=true` et
`review_required_before_business_action=true` pour **toutes** les lignes.

## Exécution — Git Bash Windows (à la racine `sillage-ia`)

Pré-requis : livraisons M3 V1/V2/V3 déjà présentes, Python 3.12 avec les
dépendances de V3 (`pip install -r M3/optimisation_v3/requirements.txt`).

```bash
cd ~/Projects/Givaudan/sillage-ia

# 1. Tests du contrat V3.1 (pas besoin de GT150 complet)
py -3.12 -m pytest M3/pretest_v31/tests/test_v31.py -q

# 2. Contrat réel pour le premier agent (sans réentraînement)
py -3.12 M3/pretest_v31/src/consolider_agent.py \
  --payloads M3/runs/agent_persistence_v3_oct2026_001/agent_payloads_enrichis_v3.json \
  --manifest M3/runs/agent_persistence_v3_oct2026_001/run_manifest.json \
  --out M3/runs/pretest_decisions_v31_001

# 3. Audit réel de validation de développement (TEST non ouvert)
py -3.12 M3/pretest_v31/src/audit_validation.py \
  --predictions M3/optimisation_v3/pretrained/real_train94_oof_v3/predictions_validation_v3.csv \
  --report M3/optimisation_v3/pretrained/real_train94_oof_v3/rapport_v3.json \
  --out M3/runs/pretest_validation_v31_001

# 4. Ablation expérimentale — deux seeds, entraînement sur TRAIN réel seulement
py -3.12 M3/pretest_v31/src/ablation_m2_asof.py \
  --phase1 M3/runs/phase1_gt150_w24_001 \
  --out M3/runs/pretest_ablation_m2_asof_001
```

**Optionnel et strictement distinct de la validation réelle :** audit des seuls
400 scénarios DEV synthétiques de M2. Aucune valeur future ni label synthétique
n'est lue; les 200 scénarios synthétiques réservés restent fermés.

```bash
py -3.12 M3/pretest_v31/src/stress_synthetique_m2_dev.py \
  --synthetic-zip CHEMIN/VERS/SILLAGE_M2_V43_DONNEES_SYNTHETIQUES_600.zip \
  --out M3/runs/pretest_stress_m2_dev400_001
```

Tous les scripts refusent d'écraser un dossier de sortie existant. Les scripts
utilisent les données disponibles localement; rien n'est téléchargé.

## Ce qui a été réellement exécuté le 02/12/2026

| Vérification | Résultat et statut |
|---|---|
| Tests V3.1 | 6 tests réussis (consolidation, M2, qualité, contradictions, provenance) |
| Contrat sur sorties réelles V3 | 18 séries/18, 6 alertes sur 4 séries |
| Validation V3 sur DEV30 | 744 fenêtres dont 484 exploitables, 291 décisions, précision essoufflement 68,5 % |
| Bootstrap de précision essoufflement | 52,9 %–83,8 % (descriptif par concept, pas indépendant) |
| Ablation TRAIN94 | 8 497 fenêtres, 72 topics exploitables, 4 folds, seeds 42 et 2026; gains mixtes |
| Stress synthétique DEV400 | 400 concepts, 1 722 séries, dont 40 concepts d'ambiguïté; **diagnostic uniquement** |
| TEST23 | **NON OUVERT** |

Le modèle V3 actuel est conservé. Le candidat enrichi **n'est pas sélectionné**:
aucun gain fiable et stable n'a été démontré entre les deux seeds.

## Instructions pour l'agent documentaire

La sortie indique `documentary_rag.status=NOT_YET_RETRIEVED`, ce qui interdit
d'en déduire qu'une preuve documentaire existe déjà. Lors de l'intégration RAG,
chaque preuve doit recevoir au minimum : identifiant du document, organisation,
date de publication, URL ou chemin, passage cité, date d'accès, statut de droit
et périmètre géographique. Le LLM ne doit pas masquer les alertes M2/M3 ni
transformer un indice relatif en chiffre de vente.

## Statut de sortie

**Pack de préparation pré-TEST ; ce n'est pas la certification TEST23.**
Consulter `docs/PROTOCOLE_AVANT_TEST23.md` et `docs/CONTRAT_RAG_V31.md`.
