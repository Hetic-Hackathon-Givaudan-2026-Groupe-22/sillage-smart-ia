# Inventaire audité — contenu / absent / méthode de récupération

| Catégorie | Livraison Git | Disponibilité / conséquence |
|---|---|---|
| Code M2 V4 initial et tests | **Oui** | `SILLAGE_M2_V4/run_m2_v4.py`, `src/`, `tests/` |
| Code V4.1 | **Oui** | `v41/run_v41.py` |
| Code V4.2 domaine réel | **Oui** | `v42/run_v42.py` |
| Code 32 ambiguïtés et test | **Oui** | `v42/augmentation_indetermine/` |
| Code V4.3 + tests | **Oui** | `v43/run_v43.py`, `v43/tests/` |
| Code de gel et test final | **Oui** | `v43/evaluation_finale/test_final_v43.py` |
| Scripts expérimentaux V3/V3.1/V3.2 | **Oui** | `historique_codes/` |
| Code V2 complet | **Déjà dans le dépôt existant**, non dupliqué | `sillage-ml/m2_classifier_v2/` sur le dépôt historique example-rag, branche documentée |
| 7 fichiers finaux originaux CSV/JSON | **Oui** | `resultats/final_200/` |
| Figures matrices et séries synthétiques | **Oui** | `figures/` et `validation_synthetique/figures/` |
| Générateur synthétique 600 | **Oui** | `validation_synthetique/generator/` |
| Données synthétiques 600 (400 + 200) | **ZIP séparé**, non Git | 240 828 observations historiques + futurs simulés ; réserve déjà consommée |
| Vraies données GT150 TRAIN/TEST/VALIDATION | **Non**, absentes du contexte / droits à vérifier | `tools/collecter_artefacts_locaux.py` depuis **la machine du projet** |
| Source GT150 brute initiale / base maître | **Non**, absent du contexte | Collecte de l'archive complète depuis la machine si encore présente |
| Modèle réel V4.3 `joblib` | **Non**, pas de poids dans le rapport | Recopier depuis PC et contrôler SHA `533233...` |
| Manifeste du gel original complet | **Non** dans les fichiers remis | Collecter depuis le run local du PC |
| Vérités terrain nouvelles 23 TEST | **Non** | Annotation aveugle à produire ; accuracy réelle impossible |
| Réserve d'incertitudes futures indépendante | **Non** | Nouveau protocole/nouvelles familles sans fuite |
| Captures historiques Google Trends as-of | **Non** | Requis pour preuve prospective M2 → M3 |

**Provenance des résultats affichés** : rapports fournis par l'équipe pour V4.3, avec la matrice finale et les sept sorties de la réserve. **Aucune métrique calculée sur de « vrais » GT150 n'a été déduite des CSV demo du laboratoire de test.**
