# SILLAGE — rapport académique M3 V1/V2 (2 décembre 2026)

Ce dossier contient le **rapport technique académique de 10 pages**, disponible en PDF et LaTeX éditable :

- `RAPPORT_ACADEMIQUE_SILLAGE_M3_V1_V2.pdf`
- `RAPPORT_ACADEMIQUE_SILLAGE_M3_V1_V2.tex`

Il synthétise : GT150 réel, protocole par concepts, préparation des fenêtres, baselines, CNN V1 M+1/M+3/M+6, diagnostic d'intégration M1/M2, optimisation limitée de la persistance V2, résultats de validation réelle, contrat RAG, limites et plan de qualification. Les métriques proviennent des manifestes et CSV produits lors des exécutions du 2 décembre 2026. **Aucune métrique sur le TEST final réservé n'est revendiquée.**

## Recompiler la source

Avec une distribution TeX Live/MiKTeX disposant de `newtx`, `pgfplots`, `babel-french` et des paquets usuels :

```bash
latexmk -pdf -interaction=nonstopmode RAPPORT_ACADEMIQUE_SILLAGE_M3_V1_V2.tex
```

La source est autonome : les schémas et figures sont produits en LaTeX/TikZ/PGFPlots, sans images externes.

## Ajouter dans le dépôt `sillage-ia`

Depuis la racine du dépôt, après extraction du ZIP :

```bash
cd ~/Projects/Givaudan/sillage-ia
git add M3/docs/RAPPORT_ACADEMIQUE_SILLAGE_M3_V1_V2.pdf \
        M3/docs/RAPPORT_ACADEMIQUE_SILLAGE_M3_V1_V2.tex \
        M3/docs/README_RAPPORT_ACADEMIQUE_M3.md
git diff --cached --stat
```

Valider le contenu de la branche et le statut des précédentes Pull Requests avant de committer. Aucun modèle et aucune donnée privée ne sont modifiés par l'ajout de ce rapport.
