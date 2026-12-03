# Cycle autonome quotidien

```
09:00  Planificateur Windows  →  sillage_collection_job.py --run  →  sillage_daily_cycle.py
  1. Acquisition       pipeline_daily/providers/serpapi_trends.py   (fournisseur sous licence)
  2. Contrôle          pipeline_daily/collector.py                  (schéma, provenance, doublons, SHA-256)
  3. Compatibilité     pipeline_daily/releases.py                   (release datée ou refus motivé)
  4. M1                M1/sillage/pipeline.py                       (détecteur d'origine)
  5. M2 / M3           POST /v1/agent1/run                          (modèles gelés, aucun réentraînement)
  6. M4                POST /v1/agent2/analyze
  7. M5                POST /v1/agent3/report
  8. Sauvegarde        pipeline_daily/data/cycles/<run_id>/cycle.json + table `cycles`
  9. Restitution       GET /v1/sillage/latest · POST /v1/sillage/analyze (dernier cycle par défaut)
```

Toutes les étapes 5 à 7 passent par l'unique FastAPI `sillage_api:app`, en interne (pas de seconde API).

## Source de données

- **Fournisseur :** API Google Trends de SerpApi (`provider=licensed_api`). La clé est lue dans `SERPAPI_API_KEY`
  (variable d'environnement du compte qui exécute la tâche), jamais écrite sur disque ni dans les journaux.
- **Pas de nouvelles requêtes :** chaque série est re-téléchargée avec la *recette* de l'export d'origine du GT150
  (mêmes termes, même pays, même groupe de comparaison à 5 termes, même début de fenêtre). 261 requêtes couvrent
  les 636 séries ; seule la fin de fenêtre avance au dernier mois complet. Les mois `partial_data` sont ignorés.
- **Coût :** le connecteur n'est appelé que lorsqu'un nouveau mois complet existe et n'a pas encore de release,
  soit environ 261 requêtes par mois. Les autres jours, le cycle s'arrête à `UP_TO_DATE`.
- `pytrends` / scraping direct : exclus (non autorisés).
- Sans clé : statut `PROVIDER_UNAVAILABLE`, code retour 2, et l'API continue de servir le dernier cycle valide.
  Un export autorisé déposé dans `pipeline_daily/data/inbox/` (format du collecteur) est toujours traité.

## Compatibilité temporelle (`pipeline_daily/releases.py`)

Le GT150 gelé n'est jamais modifié ni complété. Un snapshot devient une **release datée** utilisable par les modèles
seulement si :

1. il est plus récent que 2026-10 et couvre 2019-01 → as_of sans trou ;
2. chaque série a un seul périmètre de normalisation, des valeurs 0–100, aucune ligne synthétique ;
3. il porte sur les mêmes séries et requêtes que le GT150 ;
4. chaque série garde la même forme que le GT150 sur les mois communs (corrélation ≥ 0,80), sinon elle est écartée
   et listée dans `release.json` ;
5. au moins 90 % des séries passent.

Sinon : `REJECTED_NOT_NEWER_THAN_FROZEN` ou `REJECTED_INCOMPATIBLE`, et aucun modèle n'est lancé sur ces données.
`/v1/agent1/run`, `/v1/agent2/analyze` et `/v1/agent3/*` acceptent un `as_of_month` postérieur à 2026-10
**uniquement** s'il existe une release publiée pour ce mois (empreinte SHA-256 vérifiée à chaque chargement).
Les modèles (M2 V4.3, M3 V1/V2/V3) et leurs empreintes ne changent pas.

## Reprise et idempotence

- Un export déjà importé (même SHA-256) n'est pas réimporté ; une release existante n'est pas reconstruite.
- Un cycle déjà calculé sur la même release n'est pas recalculé (`UP_TO_DATE_NO_RECOMPUTE`, sauf `--force`).
- En cas d'erreur, le cycle est enregistré `FAILED` avec sa trace ; `latest.json` n'est pas modifié ;
  le cycle suivant reprend à l'étape qui a échoué.
- Verrou : deux exécutions simultanées sont impossibles (`sillage_collection_job.py`).

## Installation (équipe Tech)

```powershell
copy automation\collection_config.example.json automation\collection_config.json
[Environment]::SetEnvironmentVariable("SERPAPI_API_KEY", "<clé>", "User")
py -3.12 sillage_daily_cycle.py --provider none      # test sans acquisition
py -3.12 sillage_collection_job.py --check
powershell -ExecutionPolicy Bypass -File automation\install_daily_task.ps1
```

Code retour : `0` = cycle réussi ou à jour ; `2` = source indisponible, export rejeté, release refusée ou cycle échoué
(visible dans `LastTaskResult` et `automation/last_collection.json`).

## Recette automatisée

`pytest pipeline_daily/tests/test_daily_cycle.py` (8 tests) : deux cycles consécutifs, doublon, source indisponible,
période incompatible, série incohérente écartée, reprise après erreur. Le fournisseur y est simulé : il rejoue les
valeurs réelles du GT150 et ajoute un mois 2026-11 **de test** (dernière valeur répétée) dans un dossier temporaire.
La validation sur données réellement acquises demande la clé fournisseur (voir checklist du README).

## Limites

- Google Trends mesure un intérêt de recherche relatif, pas des ventes. Les modèles ne sont pas recalibrés sur les
  nouvelles périodes : la release vérifie la compatibilité des données, pas la performance des modèles après 2026-10.
- Le corpus RAG n'est pas enrichi automatiquement : aucun document non validé ne devient une preuve
  (`auto_approve_documents=false`). M5 consomme les nouvelles séries Google Trends et le catalogue existant.
