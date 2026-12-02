# Statut d'evaluation et limites non negociables

- Statut : `TEST23_FINAL_SCORED_ONCE_NO_REFIT`.
- TEST : 23 concepts distincts, 107 series pays, 2782 previsions numeriques.
- 642 fenetres de persistance, 436 eligibles qualite, 236 decisions accepteees.
- CNN V1 MAE M+1 = 6.3104 vs baseline 6.3679; M+3=8.4860 vs 9.9484;
  M+6=7.5064 vs 8.2632.
- V3 sur decisions acceptees : balanced accuracy 83.52%, couverture eligible 54.13%,
  precision maintien 93.59%, precision essoufflement 63.75%.
- Critere de precision essoufflement >=80% NON satisfait. 4 criteres sur 5.
- V2 comparateur secondaire n'est pas systematiquement inferieur sur essoufflement.
- Intervalles par bootstrap de concept descriptifs, non garantie de production.
- Data Google Trends retrospectivement normalisees; aucune etiquette commerciale.
- No refit; TEST consomme une seule fois; pas de nouveau tuning sur TEST.
- RAG documentaire OFF/CAA: non fourni dans les artefacts charges et non encore valide.

## Archivage complet de la source

Le sous-dossier `source_snapshot/M3/resultats_phase2_cnn_w24` est **historique** et n'est
pas la référence du modèle V1 gelé. Les poids gelés sont doublés dans
`frozen_models/cnn_v1_frozen.pt`. L'intégralité des 93+ fichiers source,
y compris les fichiers normalement exclus par `.gitignore`, est conservée
dans `SOURCE_SNAPSHOT_COMPLETE.tar.gz`. Une publication Git de ce fichier
permet de garder le snapshot identique sans dépendre des règles d'ignore
internes héritées du dépôt de développement.
