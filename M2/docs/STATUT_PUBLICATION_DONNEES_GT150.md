# Publication du jeu M2 — addendum de reproductibilité

Cette version ajoute les exports GT150 réels et synthétiques ainsi que les poids entraînés après la publication initiale du code. Les passages plus anciens indiquant que les données ne sont pas incluses décrivent **l'état de la première release** et ne sont donc plus à jour sur la branche de publication des données.

- Source : **Google Trends** — https://trends.google.com/ ; indicateurs relatifs 0–100, **pas** des volumes de vente.
- Collecte technique : 147 concepts / 59 784 lignes, cinq marchés ; les rejets et la provenance technique sont conservés. Le statut TECH_PASS n'implique pas validation métier.
- Partitions réelles : TRAIN 94 (38 070), TEST 23 (10 058), validation historique 30 (11 656) ; partitions disjointes.
- Synthétique : 400 concepts développement et 200 scénarios du test final **déjà consommé** ; et 32 ambiguïtés d'entraînement spécifiques. Ne pas traiter la réserve de 200 comme test encore indépendant.
- Modèle V4.3 : SHA-256 `5332338396a67789fabc31125d547060b19f403976eb40aae96f277f85653f04`.
- Résultat final 95,83 % sur **120 scénarios synthétiques**, pas sur les 23 TEST réels sans vérité terrain indépendante.
- Le script historique `verifier_depot_git.py` était un contrôle anti-publication de la première release ; il refusera volontairement ces données. La publication volontaire se contrôle via `preparer_publication_donnees.py inspect`.

**Droits :** Google indique que ses données peuvent être utilisées avec attribution, sous réserve de ses Conditions d'utilisation. La diffusion en masse des extractions et tout contenu tiers doit être vérifiée pour la méthode de collecte utilisée.
