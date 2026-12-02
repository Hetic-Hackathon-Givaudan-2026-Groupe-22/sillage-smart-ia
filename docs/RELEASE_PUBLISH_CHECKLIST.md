# Publication finale : checklist bloquante

- [x] Architecture : **3 agents, 1 FastAPI, 1 Swagger**.
- [x] Intégration locale `POST /v1/sillage/analyze` : les 3 agents présents et HTTP 200.
- [x] Chat historique/décembre : HTTP 200, contexte et 2 passages RAG dans 1 note dérivée.
- [x] Qwen local : `CHAT_ANSWER` obtenu ; citation IDs contrôlés, pas validation sémantique complète.
- [x] Inférence M2/M3 gelée à partir d'un événement M1 réel : 5 marchés ; modèle vérifié ; sans refit.
- [x] Collecteur Windows : tâche testée localement ; amont Google Trends non automatique.
- [ ] **Détecteur M1 réexécutable depuis clone** : son code/inputs doivent être contrôlés séparément ; l'événement M1 utilisé dans `/run` ne remplace pas ce test.
- [ ] Tous les fichiers de code requis présents **et versionnés** dans le nouveau repo.
- [ ] Droits de publication établis pour les poids/datasets/exports inclus dans le Git public.
- [ ] Archive locale d'artefacts remise à l'équipe par un canal autorisé si non publiables.
- [ ] Installation testée sur **clone neuf** avec les données autorisées.
- [ ] `.env` et jetons exclus ; endpoints protégés si l'API est exposée sur Internet.
- [ ] GitHub public créé dans l'organisation officielle et commit/push vérifiés.

**Statut :** VALIDATION LOCALE EFFECTUÉE / PUBLICATION AUTONOME EN ATTENTE DE CONTRÔLE. Ne pas cocher les étapes manquantes automatiquement.
