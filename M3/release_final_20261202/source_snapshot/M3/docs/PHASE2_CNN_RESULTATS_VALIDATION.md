# SILLAGE — M3 Phase 2, premier CNN 1D multihorizon (candidat expérimental)

**Date de calcul :** 2 décembre 2026
**Source :** fichiers réels GT150 préparés en M3 Phase 1, SHA-256 GT150 `c52ad6010a4854543a217005af00c1e66829b7e5e776245da76e1fa97d751c13`.
**Modèle M2 V4.3 :** strictement inchangé ; **aucune caractéristique M2 ou M1 utilisée dans cette première expérience M3**.
**Jeu TEST final :** non ouvert, non utilisé à l'entraînement, pour le choix des paramètres ou dans l'évaluation ci-dessous.

## Données, partitions et objectifs

- Historique initial janvier 2019 — octobre 2026, 147 concepts, 636 séries concept/pays, 59 784 mesures mensuelles GT150.
- TRAIN : 94 concepts disjoints, 405 séries, **53 055 fenêtres** de 24 mois, cibles uniquement jusqu'à octobre 2024.
- VALIDATION : 30 concepts disjoints, 124 séries, **3 224 fenêtres** de 24 mois, cibles décembre 2024 — octobre 2025.
- TEST : 23 concepts distincts, **aucune cible matérialisée ni consultée** ; sa première ouverture doit être postérieure au gel de l'architecture et du protocole.
- Horizons : M+1 (1 364 exemples validation), M+3 (1 116), M+6 (744).

Ces fenêtres partagent souvent des mois, et ne sont donc pas des exemples statistiquement indépendants. La validation teste la généralisation à des concepts inconnus mais pas la capacité prospective au sens strict.

## Architecture entraînée

CNN 1D compact : Conv1d 1→16 (kernel 5), Conv1d 16→32 (kernel 3), pooling adaptatif, puis petit MLP avec encodage de l'horizon et des statistiques **observables à la date t**. La sortie CNN est une **correction résiduelle** (plafonnée à ±30 points) de la meilleure baseline simple fixée par horizon : M+1 dernière valeur, M+3 moyenne mobile 3 mois, M+6 valeur du même mois de l'année précédente. Le résultat est borné dans [0,100] uniquement à l'inférence.

Ce modèle est volontairement un *hybride CNN + baseline*, pas un CNN pur. **Il doit être comparé aux trois baselines séparément et au point de départ hybride**, pas être présenté comme un gain entièrement imputable aux convolutions. Les choix des baselines proviennent des résultats de validation de la phase 1 ; ils font donc partie de la sélection sur validation.

- PyTorch CPU, graine 42, AdamW, Huber (SmoothL1), batch 512 ; jusqu'à 20 époques, patience 5.
- L'époque retenue est **19** sur MAE de validation (pas de fit sur VALIDATION).
- Entraînement reproductible par `M3/entrainer_cnn1d.py`. Des écarts numériques modestes sont possibles entre versions PyTorch et systèmes.

## Résultats — VALIDATION réelle exclusivement

**MAE en points d'indice Google Trends (0–100), plus faible = mieux.**

| Horizon | Baseline la plus forte | CNN 1D hybride | Gain absolu | Gain relatif |
|---|---:|---:|---:|---:|
| M+1 | 5,7053 | **5,2440** | +0,4612 | +8,08 % |
| M+3 | 8,3632 | **7,1051** | +1,2581 | +15,04 % |
| M+6 | 8,5632 | **7,4677** | +1,0954 | +12,79 % |

- MAE globale pondérée par fenêtre : **6,4014** pour le CNN contre **7,2848** pour les baselines choisies par horizon (gain 12,13 %).
- Intervalles descriptifs bootstrap par **concept** (3 000 rééchantillonnages) du gain absolu :
  - M+1 : [0,163 ; 0,752], 20 concepts sur 30 améliorés en moyenne ;
  - M+3 : [0,491 ; 2,076], 19 sur 30 ;
  - M+6 : [0,467 ; 1,790], 21 sur 30.
- **Point faible : sur la Corée du Sud à M+1**, MAE CNN 5,789 contre 5,423 pour la dernière valeur : **dégradation d'environ 0,366 point**.
- L'objectif interne d'au moins **10 %** de gain par horizon **n'est pas atteint à M+1**. Le modèle reste un **candidat de développement**, pas un modèle commercial validé.

L'évaluation de validation a aussi servi à choisir l'époque, le type d'architecture et les baselines : **ces scores ne représentent pas un test final indépendant**. Les intervalles bootstrap sont seulement descriptifs sur cette validation.

## Limites scientifiques et risques de biais

1. Les indices Google Trends sont relatifs à leur fenêtre d'export. Notre normalisation est **rétrospective** et peut refléter un maximum observé après la date de prévision, même quand les entrées sont correctement tronquées. Cette étude **n'est pas une validation prospective parfaite**.
2. Beaucoup de séries sont faibles ou creuses : **104/636 (16,35 %) ont au moins 90 % de zéros**. Il faut analyser ces sous-groupes et limiter les fausses certitudes.
3. Le TEST final reste entièrement réservé ; **ne pas l'ouvrir pour choisir des paramètres**.
4. Ce CNN n'utilise ni M1 ni M2. L'ablation M3 vs M3+M2 devra employer des **sorties M2 véritablement recalculées à date et issues d'un protocole sans fuite de paramètres** ; le modèle M2 courant a été ajusté sur des données allant jusqu'en 2026 et ne doit pas servir directement de feature sur des fenêtres 2024/25.
5. Ces scores prédisent un **indice de recherche** et ne démontrent ni ventes futures ni durée de vie commerciale.

## Reproduction sous Windows Git Bash

À la racine `sillage-ia`, après avoir extrait le présent ZIP sans écraser M3 Phase 1 :

```bash
cd ~/Projects/Givaudan/sillage-ia
py -3.12 -m pip install -r M3/requirements_cnn.txt
py -3.12 -m pytest M3/tests/test_cnn1d.py -q
py -3.12 M3/entrainer_cnn1d.py --phase1-run phase1_gt150_w24_001 --run-id cnn_w24_v1 --epochs 20 --patience 5
```

Les résultats seront dans `M3/runs/cnn_w24_v1/` (ignore Git, non écrasé). Le ZIP contient également les résultats **déjà calculés** dans `M3/resultats_phase2_cnn_w24/`, avec les poids `.pt` du candidat pour examen local. Les fichiers de poids `.pt` sont ignorés par le `.gitignore` historique de M3 ; ne pas supposer qu'un commit normal les publie.

L'archive de résultats contient des métadonnées et des prédictions de validation; **aucune cible du TEST**.

## Décision

**GO pour poursuivre la phase 2 expérimentale** (analyse par pays / par intensité, stabilité des erreurs, variantes contrôlées) avant le gel. **NO GO pour déclarer M3 prêt commercialement**, pour annoncer une précision en production ou pour lancer le TEST à ce stade.
