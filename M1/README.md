# M1 — détecteur statistique (copie d'origine, non modifiée)

`sillage/pipeline.py` et `sillage/__init__.py` sont copiés **à l'identique** depuis
`sillage-ml/m1_detector/sillage/` (baseline `M1-statistical-baseline-0.3.0`, voir `MODEL_CARD_M1.md`).

| Fichier | SHA-256 |
|---|---|
| `sillage/pipeline.py` | `abb82501b024adb62eb95f6f4dcf70d64aeaf2b21064ffa8a76966f1ff37b7fc` |
| `sillage/__init__.py` | `e1379c2ff2fc7e2dc56d7792dafc99d93df8035fae18bdc9947275e5da81dbc5` |

Seule la fonction `detect()` est appelée par `sillage_daily_cycle.py`, en mensuel, avec les paramètres
de la fiche modèle (fenêtre 12 mois, croissance sur 4 mois, z ≥ 3, croissance ≥ 25 %, cooldown 4 mois).
Contrôle de reproduction sur le GT150 gelé : l'événement réel `pistachio / JP / 2026-02`
(`robust_z = 5.56455`) du fichier `M2/integration_m1/m1_p0_4_signaux_reels_extrait.csv` est retrouvé à l'identique.

Le cycle transmet à M2/M3 les émergences des `SILLAGE_M1_RECENT_MONTHS` derniers mois (6 par défaut).
