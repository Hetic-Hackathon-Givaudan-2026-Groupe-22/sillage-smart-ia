# SILLAGE — Accès de secours pour la soutenance du 4 décembre 2026

Le groupe Data & Smart IA dispose d'un tunnel HTTPS temporaire Cloudflare vers l'API FastAPI locale. Il sert de solution de secours si le déploiement Product & Tech n'est pas disponible. Il ne remplace pas le déploiement définitif.

## Accès temporaire

- Swagger : https://navigate-synopsis-attend-she.trycloudflare.com/docs
- Health : https://navigate-synopsis-attend-she.trycloudflare.com/health
- OpenAPI : https://navigate-synopsis-attend-she.trycloudflare.com/openapi.json

## Vérifications du 3 décembre 2026

- Recette locale : 47 tests réussis, 0 échec, 3 avertissements NumPy.
- GET /health via HTTPS : HTTP 200, service sillage-ia, trois agents déclarés.
- GET /v1/sillage/latest sans clé : HTTP 401, API key required.
- Une requête métier authentifiée depuis un autre poste reste à vérifier avant la soutenance.

## Conditions et sécurité

Le tunnel est temporaire : le PC hôte doit rester allumé et connecté, Uvicorn et cloudflared doivent rester actifs. L'adresse peut changer lors d'un redémarrage. Vérifier les liens avant la démonstration. La racine / peut renvoyer 404 ; utiliser /docs ou /health.

Les routes /v1/ requièrent l'en-tête x-sillage-api-key dans la configuration de démonstration sécurisée. Transmettre la clé uniquement aux personnes autorisées par un canal sécurisé, jamais dans Git. Ne pas exposer de documents ou données confidentiels sans autorisation. Le tunnel ne constitue ni une garantie de disponibilité ni une certification de sécurité.

## Relance locale si nécessaire

Avec l'API sécurisée déjà démarrée sur 127.0.0.1:8765 et l'autorisation d'exposition externe :

```bash
cloudflared tunnel --url http://127.0.0.1:8765
```

Communiquer la nouvelle adresse uniquement après vérification. Le barème accepte un tunnel ou un déploiement ; la note reste à l'appréciation du jury.
