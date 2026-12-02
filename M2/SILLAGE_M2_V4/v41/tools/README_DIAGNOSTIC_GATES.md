# M2 V4.1 — Diagnostic interne des 23 concepts réels

Ce script lit UNIQUEMENT les résultats du run V4.1 déjà entraîné et les résultats de développement synthétique. Il ne consulte pas les fichiers des 200 cas réservés. Il ne réentraîne ni le classificateur ni le détecteur et n'écrase aucun fichier.

Dans Git Bash, à partir de `~/Projects/Givaudan` :

```bash
py -3.12 SILLAGE_M2_V4/v41/tools/diagnostiquer_gates_reels.py --run-id v41_dev_001
```

Il produit :
- `23_decisions_causes_INTERNE.csv` : une ligne par concept, le motif exact des blocages QA, le score d'ambiguïté non calibré, les indicateurs déclenchés.
- `desaccords_historiques_INTERNE.csv` : désaccords avec les anciens labels, pour diagnostic uniquement.
- `rapport_gates_interne.json` : répartition des décisions et des scores entre TEST réel et DEV synthétique.

**Important :** Les 23 concepts réels ne sont pas annotés. Un drapeau `REVUE_AMBIGUITE` ne démontre ni erreur, ni cas indéterminé authentique. Ne pas utiliser ces résultats pour régler directement le seuil sur le TEST ou informer les annotateurs indépendants.
