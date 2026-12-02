# Rapport académique M2 V4.3 (LaTeX)

Ce dossier corrige et remplace le PDF précédent `RAPPORT_TECHNIQUE_INTEGRAL_M2_V43.pdf`.
Le rapport distingue les données réelles d'entraînement de M2 et les scénarios synthétiques ajoutés pour entraîner le détecteur d'incertitude. Il distingue également les audits sur données réelles des métriques du test final synthétique.

## Compilation

Depuis `sillage-ia/M2/docs/` :

```bash
xelatex -interaction=nonstopmode -halt-on-error RAPPORT_TECHNIQUE_INTEGRAL_M2_V43.tex
xelatex -interaction=nonstopmode -halt-on-error RAPPORT_TECHNIQUE_INTEGRAL_M2_V43.tex
```

Les figures sont chargées via `../figures/`. Les PNG correspondants sont déjà présents dans le dépôt M2, et également fournis dans l'archive de livraison corrective.

## Sources et données

- K-Means K=2 : entraînement sur les 94 concepts GT150 **réels**.
- ExtraTrees de risque : entraînement supervisé sur scénarios synthétiques DEV, atténuations et 32 émergences à futurs alternatifs.
- AUDIT TEST réel 23 : couverture mais aucune accuracy sans nouveaux labels indépendants.
- Test réservé : accuracy 95,83 % sur 120 cas **synthétiques**.

Il ne faut pas substituer une métrique synthétique à une métrique réelle dans une présentation ou un README. Les CSV GT150 et les poids `joblib` restent exclus du dépôt Git public tant que les droits de republication ne sont pas clarifiés.
