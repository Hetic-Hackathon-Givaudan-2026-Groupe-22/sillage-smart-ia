# Collecte et déclencheur quotidien

- `pipeline_daily/collector.py` importe des exports CSV amont autorisés, contrôle le schéma/la qualité, gère les snapshots et leurs journaux.
- `sillage_collection_job.py` orchestre la tâche locale à partir de `automation/collection_config.json`.
- `automation/install_daily_task.ps1` sert à installer une tâche planifiée Windows. L'horaire effectivement choisi et les droits du compte de service doivent être vérifiés au déploiement.
- **Important :** aucun connecteur automatique d'acquisition directe Google Trends n'est garanti dans cette livraison. Un statut `WAITING_FOR_PROVIDER_EXPORT` ne signifie pas un échec logiciel, mais que l'export attendu n'a pas été fourni.

## Recette minimale

1. Vérifier la configuration et les chemins relatifs sur la machine cible.
2. Fournir un fichier conforme via la procédure d'export autorisée.
3. Lancer l'import en test et vérifier le rapport de contrôle, le nombre de lignes et le SHA-256 du snapshot.
4. Installer la tâche seulement après test manuel et vérifier le dernier code retour Windows Task Scheduler.

Ne jamais prétendre que le collecteur entraîne automatiquement M2/M3 ni qu'il met à jour les poids gelés. Une nouvelle release as-of exige recalcul et qualification.
