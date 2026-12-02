# Recette de release et limites

## Tests déjà constatés sur le poste de préparation (02/12/2026)

- Assemblage local : 587 fichiers, vérification SHA-256 de la copie ; 190 ressources demandant revue avant publication.
- Tests unitaires : `PASS` selon l'audit local ; consulter `release_review/ALL_TESTS.log` pour le détail réel.
- Smoke FastAPI : `PASS` selon l'audit local, analyse multi-agents et chat sans Qwen depuis l'assemblage.
- Inférence gelée réelle : `DYNAMIC_FROZEN_INFERENCE` exécutée sur `pistachio`, 5 marchés, `no_refit=true`, empreintes vérifiées. Rapport `release_review/REAL_RUNTIME_E2E.json`.
- Qwen+RAG hybride : test local antérieur sur la note interne pistachio ; 2 passages, 1 document, 0 validation indépendante. Non garanti depuis un clone vierge.

## Commandes de recette locale

```bash
cd ~/Projects/Givaudan/sillage-smart-ia
unset SILLAGE_M5_REQUIRE_VECTOR
export SILLAGE_M5_RETRIEVAL=lexical
py -3.12 -m pytest agent1_release/tests agent2_m4/tests agent3_m5/tests pipeline_daily/tests -q
py -3.12 agent1_release/scripts/preflight.py --strict
py -3.12 scripts/validate_frozen_runtime.py
py -3.12 sillage_smart_release_gate.py
```

## Conditions restant à valider avant publication comme release autonome

1. Retrouvez l'implémentation du détecteur M1 original ; la route Agent1 prouve qu'elle **consomme** des événements M1 authentiques, pas qu'elle exécute la détection M1 elle-même.
2. Choisir et autoriser la redistribution de chaque modèle et jeu de données nécessaire aux consommateurs GitHub.
3. Tester installation **neuve et isolée** depuis les fichiers effectivement versionnés (sans les bases/caches du PC de préparation).
4. Vérifier les gardes de génération au-delà des contrôles ciblés (association valeurs–mois, concordance citation/affirmation).
5. Vérifier l'authentification et la protection des endpoints centraux avant déploiement non local.

Les 18 cas démonstratifs restent distincts de l'inférence gelée réelle. Les résultats statistiques ne prouvent pas de succès de vente.
