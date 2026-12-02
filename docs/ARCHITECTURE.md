# Architecture — SILLAGE Smart IA

## Topologie

```text
Export Google Trends / détecteur M1 en amont
      |
      v
Agent 1 : M1 (événements réels) → M2 V4.3 (classification) → M3 (prévisions)
      |                                                 \
      +------> Orchestrateur /v1/sillage/analyze <---- Agent 2 M4 (GT150 inter-marchés)
                                                       /
                                    Agent 3 M5 (GT, catalogue OFF/CAA, RAG)
      |
      v
/v1/sillage/chat : contexte structuré M1–M5 + Qwen optionnel + gardes factuelles
```

Une **unique application FastAPI** dans `sillage_api.py` monte les trois routeurs,
le routeur d'orchestration et le chat. `/docs` expose Swagger et `/openapi.json`
la définition OpenAPI réelle.

## Composants et frontières

- **Agent 1 :** route `demo/analyze` = 18 cas M1–M3 réels pré-calculés ; route `run` = inférence gelée M2/M3 à partir d'événements M1 réels, si les neuf artefacts sont présents. `agent_v1` est une dépendance runtime de cet agent.
- **Agent 2 / M4 :** premiers signaux par marché, décalages et corrélations descriptives sans preuve de causalité.
- **Agent 3 / M5 :** contexte GT, candidats OFF/CAA non validés métier, documents admissibles, BM25 + ChromaDB, Qwen optionnel et provenance.
- **Orchestrateur :** interroge les trois agents, assemble une synthèse multi-agents. La date d'analyse M1–M4 peut rester 2026-10 tandis que le chat utilise une coupure documentaire plus récente.
- **Chat :** historique fourni par le client ; aucune persistance conversationnelle serveur promise. Réponses contrôlées sur un sous-ensemble des risques factuels ; **aucune validation scientifique exhaustive** de chaque phrase de Qwen.
- **Collecteur :** import et contrôle d'exports amont fournis ; la tâche planifiée n'acquiert pas les données Google Trends toute seule.

## Deux temporalités

`as_of_month` correspond aux sorties historiques des modèles, `knowledge_cutoff_month` limite la disponibilité des documents RAG. Une note produite le 2026-12-02 peut expliquer rétrospectivement les résultats calculés à 2026-10, mais **ne doit jamais être présentée comme une preuve disponible en octobre**.

## Non-causalité et interprétation

Les indices Google Trends sont **relatifs**, pas des volumes de ventes. Les corrélations/décalages M4 ne prouvent pas la diffusion d'une tendance. Les candidats OFF/CAA nécessitent vérification ; les décisions commerciales restent humaines.
