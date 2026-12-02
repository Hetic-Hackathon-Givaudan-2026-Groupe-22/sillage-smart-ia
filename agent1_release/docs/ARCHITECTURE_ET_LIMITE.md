# Périmètre exact de l'Agent 1

L'**Agent 1** correspond à **M1 → M2 → M3**, et non à « l'agent M3 ».

```
Système de collecte / détecteur M1 existant
          |
          v
  sorties authentiques M1 (événements)
          |
          v
 Agent 1 (un APIRouter sur FastAPI centrale)
   1. validation qualité et as-of des événements M1
   2. classification M2 V4.3 gelée (concept global)
   3. CNN V1 pour M+1/M+3/M+6, V2/V3 pour maintien/risque
   4. consolidation V3.1 (contradictions, abstention)
   5. récupération facultative des documents / LLM non obligatoire
          |
          v
  sortie JSON d'aide à la décision, décision humaine

FastAPI centrale = Routeur Agent 1 + Routeur Agent 2 + Routeur Agent 3
```

La détection M1 est produite **par le détecteur déjà développé** en amont : l'Agent 1 **ne l'entraîne pas** et n'invente pas ses événements. `POST /run` permet à l'API commune d'intégrer les événements directement, ou de charger le fichier officiel M1 monté sur le serveur.

**Deux preuves à séparer :**

- Démo : 18 lignes de sortie réelles d'octobre 2026. Très utile pour l'équipe UX/API, **pas une inférence nouvelle**.
- Inférence : les modules gelés sont appelés sur le vrai GT150. Les poids M2/M3 doivent être présents, et la chaîne doit être vérifiée une fois sur la machine technique.

**Échelle des conclusions :** prédiction d'indice relatif, signaux de persistance sur six mois, abstention et revue. Pas de probabilité de confiance calibrée ni de prévision de ventes.
