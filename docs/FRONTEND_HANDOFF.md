# Passation équipe Data / frontend

**Point d'accès local** : `http://127.0.0.1:8000` et schéma exact `/openapi.json`. Ne pas reconstituer le contrat depuis des captures ; générer les types clients depuis le schéma réel si nécessaire.

| Flux | Endpoint | Usage |
|---|---|---|
| Exemples Agent 1 | `GET /v1/agent1/demo/cases` | Découvrir les cas archivés |
| Analyse historique Agent 1 | `POST /v1/agent1/demo/analyze` | Restituer un cas, pas recalculer |
| Inférence gelée Agent 1 | `POST /v1/agent1/run` | Calcul depuis événements M1 autorisés |
| Comparaison marchés | `POST /v1/agent2/analyze` | M4, descriptif, non causal |
| Analyse documentaire | `POST /v1/agent3/report` | M5 avec preuve et provenance |
| Analyse Smart | `POST /v1/sillage/analyze` | Contexte 3 agents |
| Chat Smart | `POST /v1/sillage/chat` | Réponse conditionnelle Qwen |

Exemples dans `examples/`. `use_llm=false` fournit une restitution sans génération. `as_of_month` et `knowledge_cutoff_month` doivent être présentés distinctement dans l'interface. Respecter les statuts de blocage/absence documentaire et ne pas afficher `ANSWER_WITH_CITATIONS` comme validation de chaque affirmation. Exposer `model_forecasts` depuis les données structurées du modèle plutôt que recopier les chiffres du texte Qwen.

Afficher le nombre de **documents uniques**, pas seulement le nombre de passages. Ne pas traiter une note interne comme une validation externe.
