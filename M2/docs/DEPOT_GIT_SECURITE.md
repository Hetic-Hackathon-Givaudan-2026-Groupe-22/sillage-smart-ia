# Publication sécurisée dans le dépôt sillage-ia

Le dépôt officiel de livraison est **https://github.com/Hetic-Hackathon-Givaudan-2026-Groupe-22/sillage-ia** (public). L’archive doit être décompressée à la racine du clone : elle crée **M2/**, sans modifier `main` ni les autres modules M1/M3/M4/M5.

Le compte GitHub actuellement connecté à ChatGPT dispose de **lecture seule** sur le dépôt. Le `git push` doit être réalisé dans Git Bash avec un compte disposant de la permission **Write** (demander à l’administrateur si « 403 »).

**Étapes :**

```bash
cd ~/Projects/Givaudan
git clone https://github.com/Hetic-Hackathon-Givaudan-2026-Groupe-22/sillage-ia.git
cd sillage-ia
git switch -c feat/m2-v43-release
# Décompresser ici le ZIP qui contient M2/ (et non dans Givaudan/).
py -3.12 M2/tools/verifier_release.py
py -3.12 M2/tools/verifier_depot_git.py
git add M2
py -3.12 M2/tools/verifier_depot_git.py
git status --short
git diff --cached --stat
git commit -m "feat(m2): release V4.3 reproductible avec historique et evaluation"
git push -u origin feat/m2-v43-release
```

Si le dossier `sillage-ia` existe déjà, **ne pas recloner** : entrer dedans et faire `git status`, `git pull --ff-only` avant de créer la branche. Ne pas écraser un dossier M2 préexistant.

**Règle pour les données :** leurs emplacements sont bien **dans `M2` en local**. Les CSV Google Trends, sources externes et poids exacts du modèle sont **ignorés par Git** tant que les droits ne sont pas établis. Les synthétiques générés par l’équipe peuvent être publiés séparément si leur provenance et leur taille conviennent. Un script contrôle les fichiers indexés par Git pour empêcher toute publication involontaire.

Ne jamais utiliser `git add -f`, `git push --force` ni modifier la protection de branche pour contourner ces règles.
