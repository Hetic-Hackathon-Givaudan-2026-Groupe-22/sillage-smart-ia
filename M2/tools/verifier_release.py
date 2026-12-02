#!/usr/bin/env python3
"""Sanity + conformité sur les fichiers publics de la release; aucune donnée réelle requise."""
from __future__ import annotations
from pathlib import Path
import json, csv, hashlib, sys
ROOT=Path(__file__).resolve().parents[1]
checks=[
 'SILLAGE_M2_V4/src/m2_model.py',
 'SILLAGE_M2_V4/run_m2_v4.py',
 'SILLAGE_M2_V4/v41/run_v41.py',
 'SILLAGE_M2_V4/v42/run_v42.py',
 'SILLAGE_M2_V4/v42/augmentation_indetermine/run_augmentation.py',
 'SILLAGE_M2_V4/v43/run_v43.py',
 'SILLAGE_M2_V4/v43/evaluation_finale/test_final_v43.py',
 'SILLAGE_M2_V4/validation_synthetique/generator/generer_base_synthetique.py',
 'docs/RAPPORT_TECHNIQUE_INTEGRAL_M2_V43.md',
 'figures/01_matrice_confusion_120.png',
 'figures/02_accuracy_par_famille.png',
 'figures/06_courbes_5_erreurs.png',
 'resultats/final_200/rapport_FINAL_SYNTH_V43.json',
 'resultats/final_200/erreurs_binaires_120.csv',
 'resultats/final_200/matrice_confusion_120.csv',
 'resultats/final_200/predictions_et_labels_120_clairs.csv',
 'resultats/final_200/80_anciens_indetermines_diagnostic_NON_GT.csv',
]
missing=[x for x in checks if not (ROOT/x).is_file()]
if missing:raise SystemExit('MANQUANTS : '+repr(missing))
report=json.loads((ROOT/'resultats/final_200/rapport_FINAL_SYNTH_V43.json').read_text(encoding='utf-8-sig'))
if report['matrix_binary_120']!=[[56,4],[1,59]] or report['n_clear_label_generator']!=120 or report['n_total']!=200:
 raise SystemExit('Matrice/rapport inattendus; arrêter publication')
for fn,n in [('erreurs_binaires_120.csv',5),('predictions_et_labels_120_clairs.csv',120),('80_anciens_indetermines_diagnostic_NON_GT.csv',80)]:
 with (ROOT/'resultats/final_200'/fn).open(encoding='utf-8-sig',newline='') as f:
  if sum(1 for _ in csv.DictReader(f))!=n:raise SystemExit('Effectifs invalides '+fn)
# La release publique doit être sûre. Après collecte dans M2 en local, les données
# privées peuvent exister : seul l'index Git permet de savoir si elles seraient publiées.
# verifier_depot_git.py contrôle strictement les chemins effectivement stagés.
for p in ROOT.rglob('*'):
 if not p.is_file():continue
 rel=p.relative_to(ROOT).as_posix()
 private=rel.startswith(('SILLAGE_M2_V4/data/', 'SILLAGE_M2_V4/models/', 'data/collecte_gt150/', 'data/private_data/')) or '/runs/' in rel or '/datasets/' in rel or '/jeu_synthetique_600_v1/data/' in rel
 if not private and (rel.endswith('.joblib') or rel.endswith('.pkl') or p.name.startswith(('TRAIN_94_','TEST_23_'))):
  raise SystemExit('Fichier binaire ou dataset en dehors du périmètre privé : '+rel)
# Contrôler que les sources figées sont non modifiées
manifest=ROOT/'provenance/manifest_fichiers_publics_sha256.json'
if manifest.is_file():
 index=json.loads(manifest.read_text(encoding='utf-8'))
 for k,v in index['files_sha256'].items():
  current=ROOT/k
  if not current.is_file() or hashlib.sha256(current.read_bytes()).hexdigest()!=v:
   raise SystemExit('Empreinte invalide: '+k)
print(json.dumps({'status':'GIT_RELEASE_STRUCTURE_ET_RESULTATS_OK','n_checked_files':len(checks),
                  'matrix':report['matrix_binary_120'],'holdout_consumed':report['reserve_lue_apres_gel'],
                  'local_private_data_allowed_if_gitignored':True,'publish_safety_check':'executer_tools/verifier_depot_git.py'},ensure_ascii=False,indent=2))
