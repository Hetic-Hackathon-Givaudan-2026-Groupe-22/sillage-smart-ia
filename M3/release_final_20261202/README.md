# SILLAGE M3 - Release scientifique finale (2026-12-02)

**Final signifie : configuration d'evaluation gelee et TEST23 definitivement consomme.**
Cela ne signifie pas que tous les criteres ont ete atteints : **4/5**, l'alerte
« essoufflement » reste insuffisamment precise (63.75% vs seuil 80%).

## Inventaire de l'archive

- `source_snapshot/M3/`: tous les fichiers source de toutes les phases, CNN V1, V2,
  V3, V3.1, scripts de controle et epreuve TEST23, avec correctif final V1. La copie integrale est egalement figee dans `SOURCE_SNAPSHOT_COMPLETE.tar.gz`.
- `data_train_validation/`: donnees reelles TRAIN/VALIDATION 24 mois, metadonnees,
  manifeste et audit qualite. Aucune donnee synthetique n'a servi a entrainer M3.
- `outputs_dev/`: sorties reelles de l'inference M1/M2/M3 sur les quatre concepts,
  et contrat V3.1 du premier agent (attention : validation de developpement).
- `outputs_test23/`: predictions aveugles scellees, manifeste, observations
  revelees pour le calcul FINAL, resultats par horizon/pays/concept et diagnostic.
- `proofs/`: fichiers de gel et de preflight A COPIER depuis le poste original.
- `docs/RAPPORT_SCIENTIFIQUE_FINAL_M3.pdf` et `.tex`: bilan academique final.
- `frozen_models/`: poids EXACTS V1, V2, V3 et baseline V2 verifies SHA-256.
- `MANIFEST_RELEASE_SHA256.json`: empreintes SHA de tous les fichiers livrables.

## Donnees GT150 completes, partitionnement et gel

La base GT150 complete et l'index de repartition TRAIN/VAL/TEST existent **dans M2**
mais ne figuraient pas parmi les documents televerses ici. **Aucune copie n'a ete
inventee**. Le script `archive_local.py` verifie leurs SHA reels et recupere le
`freeze.json` original (hash a9d42c...). Il n'ecrase rien et s'arrete en cas de
changement. Avec `--archive-raw-local`, il les copie dans `private_raw/`, ignore
par Git pour eviter la duplication et la republication sans examen de droits.

Depuis la racine du depot :

```bash
py -3.12 M3/release_final_20261202/scripts/verify_bundle.py
py -3.12 M3/release_final_20261202/scripts/archive_local.py --archive-raw-local
```

`archive_local.py` produit `proofs/freeze_001_verified.json` et un manifeste local.
Le fichier gel **doit** correspondre a la signature preenregistree, sans ajustement
post-TEST. Si le script se bloque, ne pas forcer une empreinte.

## Regles d'interpretation

- M1 detecte, M2 qualifie (buzz/tendance), M3 prevoit un signal statistique.
- Le CNN V1 prevoit l'indice de recherche a M+1/M+3/M+6 ; V3 qualifie la
  persistance de recherche a six mois **relative a une regle quantitative**.
- L'horizon n'est **pas** la duree de vie d'une tendance commerciale.
- Scores V3 non calibres, aucune mesure directe des ventes.
- En cas d'« essoufflement », RAG et analyste doivent verifier ; ne pas
  mettre fin automatiquement a une piste d'innovation.
- Le TEST23 est consomme : il est interdit de regler un nouveau modele sur
  ses resultats puis de l'appeler TEST independant.

## Application

`agent_v1/` est le **premier agent operationnel** sur 18 cas reels connus,
avec un moteur documentaire local verifiable (aucun document OFF/CAA invente)
et une synthese LLM optionnelle. Voir son README.

## Demarche Git recommandee

Ajouter le dossier `M3/release_final_20261202/` et `agent_v1/` seulement.
Ne pas faire `git add .` : d'autres historiques M2 locaux sont modifies.
Les copies GT150 brutes sous `private_raw/` sont ignorees volontairement.
