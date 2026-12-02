# M4 : contrat minimal attendu pour le raccordement M5

L'équipe Data conserve le modèle M4 et sa validation scientifique. Ce paquet **n'invente aucun résultat M4**.

Le dépôt de l'équipe doit exposer un `APIRouter` Python importable (convention : `agent2_m4.router:router`), et une fonction de calcul utilisable par l'orchestrateur interne, avec un contrat JSON stable :

```json
{
  "schema_version": "sillage_agent2_m4_v1",
  "topic_id": "<slug_reel>",
  "as_of_month": "YYYY-MM",
  "markets_analyzed": [],
  "lead_market_candidate": null,
  "lag_months_by_market": {},
  "evidence": [],
  "limitations": [],
  "human_decision_required": true
}
```

Exemple de structure : **pas une prédiction**.

Pour M5, `agent2_payload` peut être absent jusqu'à la fusion. L'API globale ne doit pas déclarer les trois agents prêts tant que M4 n'est pas monté et évalué. `SILLAGE_REQUIRE_AGENT2=true` sur le serveur de recette bloque volontairement le démarrage si l'import M4 échoue.

La méthode M4 doit distinguer corrélation et causalité ; éviter les comparaisons de volumes entre exports GT normalisés indépendamment ; réserver un test indépendant hors tuning.
