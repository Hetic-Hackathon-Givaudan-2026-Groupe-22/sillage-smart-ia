# RAG, Qwen et contrôles d'intégrité

## M5 documentaire

La récupération lexicale BM25 et la recherche vectorielle Chroma avec `nomic-embed-text` via Ollama peuvent être combinées en hybride (RRF). Le RAG filtre les documents selon leur `published_at`, `available_at`, droits et `knowledge_cutoff_month`. La recherche est **sans document admissible** si aucun passage temporellement et juridiquement éligible n'est présent.

Une réponse `RETRIEVAL_ONLY` signifie que le RAG a recherché les documents sans demander une génération à Qwen. Dans le chat, Qwen peut malgré tout utiliser les sorties structurées M1–M4 quand aucun document RAG n'est disponible ; les deux statuts sont indépendants.

## Provenance

Distinguer **passages récupérés**, **documents uniques** et **documents validés indépendamment**. Deux citations de passages issus d'une note interne dérivée ne sont pas deux validations externes. Le lien Google Trends sous-jacent est un `underlying_data_url`, pas l'URL de la note.

## Contrôles de génération

Les contrôles actuels comparent certains noms de pays, dates explicites et identifiants de citations présents dans les passages récupérés ; une erreur détectée peut bloquer la réponse ou déclencher un repli déterministe. Ils ne valident **pas** chaque nombre associé à chaque mois, ni chaque proposition générée.

Dans le chat, `history` est géré par le client ; ne pas exposer l'historique de conversations comme un stockage serveur. Toutes les conclusions restent sujettes à validation humaine.

## Déploiement prudent

L'Ollama local peut être activé avec `SILLAGE_QWEN_PROVIDER=ollama`, `SILLAGE_QWEN_MODEL=qwen3.5:4b` et `SILLAGE_OLLAMA_HOST=http://127.0.0.1:11434`. Ne jamais rendre son service directement public. Vérifier l'authentification de l'API FastAPI centrale (notamment les endpoints `/v1/sillage/*`) avant tout déploiement réseau.
