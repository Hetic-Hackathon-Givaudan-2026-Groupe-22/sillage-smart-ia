# Installer le contrôle individuel M2 V4

Décompresser l’archive au niveau du dossier `Givaudan/`. Elle ajoute uniquement `SILLAGE_M2_V4/tools/audit_individuel_23.py` et des documents sous `SILLAGE_M2_V4/docs/`.

Depuis `Givaudan/` :

```bash
py -3.12 SILLAGE_M2_V4/tools/audit_individuel_23.py data
py -3.12 SILLAGE_M2_V4/tools/audit_individuel_23.py stress --run-id essai_001
```

**Les sorties sont distinctes et protégées contre l'écrasement.** La phase `data` n’accède à aucune prédiction, et la phase `stress` ne consulte aucun label et n’entraîne pas de modèle.

Lire `docs/RAPPORT_AUDIT_INDIVIDUEL_23.md`. Les métriques de classification indépendante restent indisponibles jusqu’à la fin d’une annotation métier externe et aveugle.
