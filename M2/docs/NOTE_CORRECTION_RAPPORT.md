# Correction académique du rapport M2 V4.3

Cette mise à jour conserve le dossier M2 et remplace le rapport PDF initial par une rédaction LaTeX académique de 21 pages. Le code d'entraînement et les partitions réelles ne changent pas.

Le document reflète deux apprentissages : (1) K-Means, ajusté sur 94 concepts GT150 réels ; (2) ExtraTrees, entraîné sur des scénarios synthétiques clairs et sur 32 émergences à futurs alternatifs pour identifier les risques d'incertitude. Il présente séparément les résultats sur 23 TEST réels, la référence historique 30 et la réserve synthétique de 120 clairs + 80 diagnostics.

## Installation depuis l'archive patch

1. Extraire le ZIP **dans le dossier `sillage-ia`** : sa racine contient `M2/`.
2. Confirmer `M2/docs/RAPPORT_TECHNIQUE_INTEGRAL_M2_V43.tex` et le PDF corrigé.
3. Vérifier les résultats sans modifier les données ni les poids : `py -3.12 M2/tools/verifier_depot_git.py` après `git add M2/docs M2/README.md`.
4. Committer cette correction sur la branche déjà poussée `feat/m2-v43-release`.

La compilation nécessite **XeLaTeX** et les images existantes dans `M2/figures/`. Voir `README_RAPPORT_LATEX.md`.
