# SILLAGE — TEST23 M3 : gel, prédictions scellées, évaluation unique

**Version du 2 décembre 2026.** Le TEST23 n'est **pas exécuté** par cette livraison. Elle prépare un protocole reproductible à utiliser sur le PC contenant GT150.

## Pourquoi quatre commandes et pas une seule ?

1. `preflight` vérifie les empreintes des modèles, l'intégrité de la base, les partitions et les versions logicielles. GT150 est uniquement lu sous forme d'un **hachage SHA256** ; aucun indice TEST n'est exploité.
2. `freeze` verrouille les empreintes, seuils et protocole. Une personne nommée accepte explicitement la limitation de normalisation rétrospective. Cela est un **gel technique**, pas une certification métier.
3. `predict` est **la première ouverture** de TEST23 ; le script produit des prévisions à partir des 24 mois d'historique disponibles à chaque date. **Aucune valeur future cible n'est exportée**. Fichier de prédictions scellé par SHA256.
4. `score` révèle les cibles observées et applique **une fois** les métriques préenregistrées. Il écrit le marqueur `TEST23_CONSUMED.json` dans le dossier du gel. Ne pas réentraîner, déplacer des concepts ou réexécuter en ajustant les seuils.

## Périmètre du TEST

- **23 nouveaux concepts**, **107 séries pays**, fenêtre historique de 24 mois.
- Prévisions V1 à M+1/M+3/M+6 sur des `as_of` de **novembre 2025 à septembre 2026**, selon horizon : 1 177, 963 et 642 prédictions.
- Persistance V3 (référence) et V2 (comparaison secondaire) pour 642 fenêtres ayant les six mois suivants observés : `as_of` novembre 2025 à avril 2026.
- Aucune variable M2 de 2026 réinjectée dans les historiques du TEST (risque de fuite). Les gates opérationnels M2→RAG sont validés séparément.
- Indices Google Trends relatifs et normalisés rétrospectivement, **pas** des chiffres de vente ni des données disponibles historiquement avec cette même normalisation.

## Préparation et vérification sur 30 concepts réels déjà ouverts

Extraire l'archive à la racine du dépôt `sillage-ia`, sans écraser d'artefacts historiques.

```bash
cd ~/Projects/Givaudan/sillage-ia
py -3.12 -m pip install -r M3/test23_final/requirements.txt
py -3.12 -m pytest M3/test23_final/tests/test_validation_reproduction_real.py -q
py -3.12 M3/test23_final/src/test23.py preflight --out M3/test23_final/runs/preflight_001
```

**Important :** vérifier manuellement `M3/test23_final/runs/preflight_001/preflight.json` avec l'équipe. On n'ouvre pas le TEST sur simple présomption de succès. Le script contrôle également scikit-learn==1.8.0, les SHA des modèles/données/metadata, et le contrat du proxy de six mois.

## Gel approuvé puis exécution unique

Lorsque le préflight est validé, remplacer la valeur de `--approved-by` par le vrai nom du responsable approuvant le TEST, puis exécuter :

```bash
py -3.12 M3/test23_final/src/test23.py freeze \
  --preflight M3/test23_final/runs/preflight_001 \
  --approved-by "RESPONSABLE_REEL_DU_GEL" \
  --acknowledge-retrospective-normalization \
  --out M3/test23_final/runs/freeze_001

py -3.12 M3/test23_final/src/test23.py predict \
  --freeze M3/test23_final/runs/freeze_001 \
  --authorize-test23 \
  --out M3/test23_final/runs/predictions_scellees_001

py -3.12 M3/test23_final/src/test23.py score \
  --freeze M3/test23_final/runs/freeze_001 \
  --predictions M3/test23_final/runs/predictions_scellees_001 \
  --authorize-reveal-labels \
  --out M3/test23_final/runs/evaluation_finale_001
```

Chaque sortie est protégée contre l'écrasement. En cas d'erreur, **ne pas modifier les seuils et relancer sans diagnostic** : partager le traceback et le manifeste ; préserver les résultats.

## Résultats

`evaluation_finale_001/test23_metrics.json` : résultats principaux et conditions exploratoires pré-enregistrées, métriques par marché, intervalles bootstrap descriptifs par concept.

`test23_numeric.csv` : MAE CNN V1 vs baseline pour trois horizons.

`test23_by_country.csv`, `test23_by_topic.csv` : différences de généralisation.

`persistence_scored.csv` et `predictions_scored.csv` : contiennent les cibles TEST, **ne pas publier dans un dépôt public**.

**Une fois le TEST consommé, il ne sert plus à optimiser M3.** Si les critères échouent, on documente les limites, on conçoit la future V4 sur nouvelles données, avec une future validation indépendante. Les documents RAG et la décision humaine restent séparés de l'évaluation statistique.
