# SILLAGE M3 — Phase 1 : audit + fenetres glissantes (sans entrainement)

**Objectif :** preparer le CNN 1D de forecasting sur les donnees GT150 reelles, en protegeant M2 V4.3 et le test M3.

## Commandes Windows / Git Bash depuis la racine `sillage-ia`

```bash
cd ~/Projects/Givaudan/sillage-ia
py -3.12 -m pip install -r M3/requirements.txt
py -3.12 -m pytest M3/tests/test_prepare_m3.py -q
py -3.12 M3/prepare_m3.py audit
py -3.12 M3/prepare_m3.py build --run-id phase1_gt150_w24_001
py -3.12 M3/evaluer_baselines.py --run-id phase1_gt150_w24_001
```

`prepare_m3.py audit` doit donner 147 topics, 636 series, 59784 observations, TRAIN=94/VALIDATION=30/TEST=23. Le SHA-256 du CSV `02_M3_M4_SERIES_94MOIS_TECH_PASS.csv` est verifie automatiquement.

`build` cree **uniquement** des exemples train et validation (fenetres de 24 mois, cibles M+1, M+3, M+6). La reserve TEST est seulement comptee, jamais materialisee en labels. Aucun modele n'est entraine dans cette phase.

`evaluer_baselines.py` produit les erreurs reelles sur VALIDATION pour 3 baselines (derniere valeur, saisonnier 12 mois, moyenne 3 mois). Nous choisirons ensuite l'architecture CNN 1D sur cette validation, **sans voir les targets TEST**.

## Sorties locales non publiees dans Git

```text
M3/runs/phase1_gt150_w24_001/
  manifest_phase1.json
  quality_series_audit.csv
  train_w24.npz
  train_metadata.csv
  validation_w24.npz
  validation_metadata.csv
  baselines_validation.csv
```

Ces sorties sont ignorees par Git (`M3/.gitignore`) pour eviter de publier sans controle des artefacts volumineux et pour conserver le TEST ferme. Le code est reproductible depuis GT150 present dans `M2/`.

## Gouvernance des donnees

- M2 V4.3 **gele** : aucune modification, aucune reoptimisation, aucune relance de fit.
- M1 → M2 valide techniquement sur 4 concepts P0, non exhaustif.
- Modeles d'experimentation a venir : baselines → CNN 1D → ablation M3+M2 lorsque des M2 features historiques sans fuite seront disponibles.
- **Les sorties du M2 courant ne doivent pas etre utilisees telles quelles comme features sur des labels historiques M3 avant 2026-10**, car les parametres M2 ont ete ajustes jusqu'en 2026-10.
- La normalisation retrospective GT150 limite le sens prospectif de ce backtest.

Voir [`docs/CONTRAT_M3_M1_M2.md`](docs/CONTRAT_M3_M1_M2.md).
