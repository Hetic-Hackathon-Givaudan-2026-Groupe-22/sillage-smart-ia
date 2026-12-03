# SILLAGE — Livraison API Product & Tech

## Périmètre
Une seule FastAPI (sillage_api:app), trois agents, cinq modules. Aucun entraînement au démarrage. Frontend, TLS, gateway, hébergement et ordonnanceur serveur relèvent de Product & Tech. Ne pas publier les ressources privées ni les clés dans Git.

## Installation
Python 3.12, environnement virtuel neuf, pip install -r requirements.txt puis pip check.
Restaurer les ressources du ZIP privé après vérification de son manifeste, à la racine du dépôt, sans écraser un fichier différent. Le ZIP contient les poids, GT150, catalogue, index et dernier cycle valide. Ollama et ses poids sont à installer séparément (qwen3.5:4b, nomic-embed-text); aucune génération n'est requise pour le dashboard. Le navigateur Playwright et Chromium sont nécessaires uniquement pour la découverte autorisée.

## Configuration
En staging/production, définir SILLAGE_ENV=production et les trois variables SILLAGE_SHARED_API_KEY, SILLAGE_AGENT1_API_KEY, SILLAGE_AGENT2_API_KEY avec la MÊME clé aléatoire forte, injectée par le gestionnaire de secrets. Tous les /v1/ requièrent x-sillage-api-key. Ne jamais embarquer cette clé dans le JavaScript navigateur: proxy backend Product & Tech. /health ne révèle que la disponibilité du service. Désactiver ou protéger /docs et /openapi.json à la gateway publique; HTTPS, limites de débit et taille de requête à la gateway.
Lancer: python -m uvicorn sillage_api:app --host 127.0.0.1 --port 8765
Configurer le port/host selon le réseau privé du déploiement.

## Contrat
- GET /v1/sillage/latest : cycle réel, date de référence, résultats.
- GET /v1/sillage/dashboard : pagination, filtres topic_id et country_iso2.
- GET /v1/sillage/dashboard/{topic_id}/{country_iso2} : détail M1–M5, scores, provenance, catalogue courant distinct du cycle.
- GET /v1/sillage/discovery : candidats récents, pas de prévision pour un concept inconnu.
- POST /v1/sillage/analyze : topic_id, country_iso2, markets, as_of_month optionnel, question.
- POST /v1/sillage/chat : mêmes champs, use_llm, history, knowledge_cutoff_month.
- GET /v1/agent3/catalog/{topic_id} : candidats OFF et CAA, déduplication, droits.
- GET /v1/agent3/health : couverture documentaire et configuration.
OpenAPI fournit les contrats détaillés. Les scores ne sont pas des probabilités calibrées. Les indices ne sont pas des ventes. Les nulls ne sont pas des zéros.

## Actualisation
Planifier python sillage_auto.py --provider none une fois par jour (processus unique).
Pour activer la découverte par export navigateur, confirmer l'autorisation réelle puis définir SILLAGE_BROWSER_EXPORT_AUTHORIZED=1; sinon utiliser --skip-discovery. Le flux historique peut importer un CSV autorisé dans pipeline_daily/data/inbox. Voir pipeline_daily/collector.py pour colonnes et fournisseurs admis. Le mode auto utilise une clé SerpApi autorisée, non fournie. Le mode browser historique est expérimental; le précédent test a rencontré HTTP 429. Aucun contournement.
Un mois nouveau doit couvrir les séries de référence, fenêtre continue, même normalisation par série et corrélation >=0.8, couverture >=90%. Ces critères techniques ne certifient pas la comparabilité absolue; les recettes exactes doivent être contrôlées par le fournisseur. Les nouveaux concepts hors GT150 ne sont pas pris en charge automatiquement par les modèles: qualification et historique compatible nécessaires, jamais de prédiction fictive.
Les imports non traités sont repris; une release publiée est immuable; un échec M4/M5 ne remplace pas le dernier cycle réussi. Une absence de signal M1 est un résultat valide.

## Archive privée
Arrêter l'API et suspendre la collecte pendant le packaging pour garantir la cohérence SQLite/Chroma. Vérifier les droits de transfert interne OFF/CAA et de chaque document avant partage. Le ZIP n'est pas une autorisation de redistribution.
python scripts/final_handoff.py pack --bundle ../SILLAGE_RUNTIME_PRIVATE.zip
python scripts/final_handoff.py verify --bundle ../SILLAGE_RUNTIME_PRIVATE.zip
Extraire dans une copie propre du dépôt au commit livré, pas par-dessus un environnement différent. Le ZIP n'inclut ni secrets, ni dépendances installées, ni poids Ollama, ni l'historique complet des cycles, ni la base d'import SQLite; les releases validées et leur snapshot source sont conservés. Les rapports locaux privés peuvent contenir des chemins machine: ne pas publier le ZIP.
## Limites à transmettre
GT150 de référence octobre 2026; novembre non acquis dans les derniers tests réels. Corpus RAG: deux passages d'un seul document interne du 2 décembre, exclus à la coupure octobre. Aucun droit approuvé automatiquement. Composition textuelle != ingrédient physiquement vérifié. Les tests de transition fournisseur sont simulés en dossier temporaire, non preuve d'acquisition réelle. Le déploiement et la recette sur environnement neuf restent à réaliser.
