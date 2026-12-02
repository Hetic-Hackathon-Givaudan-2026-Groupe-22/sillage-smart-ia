# Provenance, sécurité, documentation

## Traçabilité

L'Agent 1 n'a pas réentraîné les modèles. Pour chaque lancement, relever : SHA-256 du CSV des signaux M1, SHA-256 du GT150, du modèle M2 et des modèles M3. La réponse `/run` contient `m1_event_sha256`, un inventaire `model_sha256` et un statut `no_refit=true`.

Le TEST23 a été consommé une fois ; le rapport final est archivé dans `M3/release_final_20261202/outputs_test23/test23_metrics.json`. Ne jamais utiliser ses résultats pour choisir rétroactivement de nouveaux seuils tout en conservant la qualification « test indépendant ».

## Réduction des risques techniques

- SHA contrôlé **avant** de désérialiser les artefacts joblib ou Torch ; ne pas accepter de modèles externes fournis par des utilisateurs.
- Distinguer `/demo/analyze` (cas archivés) et `/run` (calcul M1→M2→M3).
- En production : clé API server-side, TLS et reverse proxy ; ne pas committer `.env`, `.joblib` M2 de confiance privée, données GT brutes non autorisées ni comptes-rendus métier sensibles.
- Journaliser les statuts, compteurs, dates et hashes ; filtrer les textes des documents et événements qui pourraient contenir des données personnelles.
- L'ingestion des documents OFF/CAA est soumise à leurs droits de diffusion et à leur provenance. Le RAG ne fait aucune récupération réseau implicite et n'invente aucune citation.
- Une alerte d'essoufflement est soumise à une revue humaine ; aucune action commerciale automatique.

## Diffusion

Le ZIP de cette mise à jour contient uniquement du **code, des exemples, des tests et la documentation**. Les données brutes GT150 et le modèle M2 `.joblib` ne sont pas redistribués dans ce ZIP, car le déploiement doit utiliser les copies gelées vérifiées sur le poste de l'équipe. Les artefacts M3 restent dans le dépôt existant et leur empreinte est vérifiée.
