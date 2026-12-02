# Artefacts gelés, données et reproductibilité

## Principe

La **réussite des tests locaux** ne prouve pas qu'un clone du Git public contient les poids, les sources GT150 et les exports OFF/CAA. L'utilisation et la redistribution de ces éléments sont deux choses distinctes. Les SHA-256 garantissent l'intégrité, **pas** les droits de publication.

## Jeu minimal requis pour reproduire le test gelé M1 → M2 → M3

Les chemins des neuf artefacts sont déclarés dans `agent1_release/settings.py`. Le test `/v1/agent1/run` nécessite le GT150 gelé, le modèle M2 V4.3, les poids M3 V1/V2/V3, la logistique V2, les rapports/manifestes et des événements M1 authentiques. Les 18 cas de démonstration sont dans `agent_v1/data/operational_m3_v31_18_reels.json`.

Sur l'ordinateur qui possède les originaux, créer **un paquet local séparé de Git**, après revue d'autorisation de transfert à l'équipe :

```bash
py -3.12 finaliser_sillage_smart_ia.py --bundle-local
```

Le fichier est généré **à côté** du dépôt, sous le nom `sillage-smart-ia-assets-LOCAL-NOT-PUBLIC.zip`. Il contient un manifeste SHA-256 des fichiers. Pour restaurer dans le clone sur un ordinateur autorisé :

```bash
py -3.12 scripts/runtime_assets.py restore --bundle /chemin/autorise/sillage-smart-ia-assets-LOCAL-NOT-PUBLIC.zip
py -3.12 agent1_release/scripts/preflight.py --strict
```

**Ne pas envoyer ce paquet sur le GitHub public sans examen des droits** (Google Trends, sources OFF/CAA, modèles, accords du hackathon). Il est également possible de distribuer les fichiers publiables via un stockage autorisé de l'équipe puis de vérifier leurs empreintes.

## Reconstruction M5

`agent3_m5/build_catalog.py` permet de reconstruire le catalogue SQLite local à partir d'exports OFF/CAA obtenus légalement et dans le format attendu (se référer au README du module). Ne pas committer `catalog.sqlite3`, les captures/exports `raw`, les index Chroma ou des documents internes. Recréer le corpus documentaire approuvé avec `agent3_m5/ingest.py` et `agent3_m5/build_vectors.py`. Le nombre de candidats ne certifie pas l'existence de preuves indépendantes.

## Inférence et démo

- Sans les poids : API/doc peuvent démarrer selon le module, mais le runtime gelé `/run` ne sera pas pleinement opérationnel.
- Sans le catalogue M5 : les endpoints catalogue peuvent être incomplets ; ne pas inventer de résultats.
- Sans corpus RAG admissible : `NO_VERIFIABLE_DOCUMENT` est **attendu** ; la synthèse structurée M1–M4 peut rester disponible.
- Qwen/Ollama se charge séparément ; le coût CPU peut être élevé sans GPU.

## Dates

- `as_of_month=2026-10` : date de l'analyse gelée.
- `knowledge_cutoff_month=2026-12` : limite de connaissance documentaire du chat.
- La note interne créée le 02/12/2026 n'existait pas en octobre, ne doit pas être présentée comme une source indépendante et n'est pas automatiquement publiable.
