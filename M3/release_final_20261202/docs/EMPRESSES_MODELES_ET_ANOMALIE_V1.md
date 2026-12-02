# Modèles réellement gelés — et distinction des anciens artefacts

| Rôle | Chemin dans l'archive | SHA-256 |
|---|---|---|
| CNN V1 de référence / TEST23 | `source_snapshot/M3/runs/cnn_w24_v1/cnn1d_multihorizon_w24_state_dict.pt` | `bd9a366d7c7d7019b5d0ee25ba5e7071c0cddb649badc20684b9efd03e4bcf62` |
| CNN V2 | `source_snapshot/M3/persistance_v2/pretrained/modele_persistence_6m_cnn_v2_state_dict.pt` | `d4e635542997ed62359f230e7777f55ff4f5510a374b91bd42f99e93f5d2d721` |
| Logistique V2 portable | `source_snapshot/M3/persistance_v2/pretrained/baseline_persistence_logistic_portable.json` | `df6477f61d1773105c37074fc1c4d5d9f5c20b69f5f829bfde4a0ce2fa6bda0c` |
| Modèle V3 principal | `source_snapshot/M3/optimisation_v3/pretrained/real_train94_oof_v3/modele_v3.joblib` | `fd195c540c5f88b601f6e1989f141fb046b6952ba7f04eae9113a1de5e4dbdd9` |

**Important.** Le fichier historique `source_snapshot/M3/resultats_phase2_cnn_w24/cnn1d_multihorizon_w24_state_dict.pt` a une empreinte DIFFERENTE (`347ae41d...`) et n'est PAS le modèle V1 gelé. Il reste dans l'archive pour la traçabilité, avec l'ancienne série de résultats. N'utilisez que `source_snapshot/M3/runs/cnn_w24_v1/...` pour reproduire le TEST23. Les validations de reproduction post-correctif utilisent `source_snapshot/M3/test23_final/references/cnn1d_v1_validation_reference_verified.csv`.
