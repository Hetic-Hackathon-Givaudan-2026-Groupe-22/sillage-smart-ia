# SILLAGE — automatisation V2

Aucun entraînement, aucune suppression de données ou de modèles. Le cycle historique
existant reste la seule voie de publication de données validées pour M1–M5.
La découverte alimentaire n'est pas une prédiction.

## Test local Windows

Python 3.12 et les dépendances existantes doivent être disponibles.
Pour la découverte : `py -3.12 -m pip install playwright` puis
`py -3.12 -m playwright install chromium`.

Vérifier la voie sans réseau de collecte :
`py -3.12 sillage_auto.py --skip-discovery --provider none`.

Si l'automatisation des exports est autorisée, définir
`SILLAGE_BROWSER_EXPORT_AUTHORIZED=1` dans l'environnement du processus puis lancer
`py -3.12 sillage_auto.py --provider none`.

Le mode none conserve GT150 ou la dernière release validée. Il importe aussi
les fichiers admissibles déposés dans l'inbox existante. Il ne télécharge pas
de nouveaux historiques. Le mode browser est expérimental et a renvoyé HTTP 429.
Ne pas relancer en boucle ni chercher à contourner la restriction.

Le rapport est écrit dans pipeline_daily/data/last_automation.json
(ou SILLAGE_PIPELINE_DATA). La découverte et le cycle ont leurs statuts propres.
Un échec de découverte ne bloque pas la tentative du cycle historique.

## Planification

Le script automation/install_safe_automation.ps1 sans argument ne crée rien.
Avec -Install, il crée une tâche distincte à 09:00, pour l'utilisateur connecté,
seulement si l'autorisation est configurée dans les variables utilisateur.
Examiner les tâches existantes avant installation : ne pas exécuter deux cycles
concurrents sur le même stockage. La tâche nécessite un PC disponible et une
session ouverte. La planification n'est pas un hébergement cloud.

## API

Lancer `py -3.12 -m uvicorn sillage_api:app --host 127.0.0.1 --port 8765`.
Tester /health, /docs, /v1/sillage/latest, /v1/sillage/discovery et
POST /v1/sillage/analyze. Les modèles et le catalogue doivent être présents
localement. Vérifier les droits de redistribution, l'authentification,
la mémoire, le stockage persistant et les besoins du frontend avant déploiement.
Aucun déploiement distant n'est effectué par cette PR.
