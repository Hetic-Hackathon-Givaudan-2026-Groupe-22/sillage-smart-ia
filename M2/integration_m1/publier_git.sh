#!/usr/bin/env bash
set -euo pipefail

# Execute from anywhere after extracting the archive at the repo root.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
cd "$ROOT"
if [[ ! -d .git ]]; then
  echo "Erreur : sillage-ia non detecte dans $ROOT" >&2
  exit 2
fi
if ! git diff --quiet || ! git diff --cached --quiet; then
  echo "Erreur : modifications deja suivies / indexees ; sauvegarder avant de publier." >&2
  git status --short
  exit 2
fi

git switch main
git pull --ff-only origin main
BRANCH='docs/m1-m2-validation-20261202'
if git show-ref --verify --quiet "refs/heads/$BRANCH"; then
  git switch "$BRANCH"
else
  git switch -c "$BRANCH"
fi

P='M2/integration_m1'
git add \
 "$P/.gitignore" \
 "$P/valider_m1_m2.py" \
 "$P/m1_p0_4_signaux_reels_extrait.csv" \
 "$P/README.md" \
 "$P/publier_git.sh" \
 "$P/docs/VALIDATION_TECHNIQUE_M1_M2_V43_2026-12-02.md" \
 "$P/docs/VALIDATION_TECHNIQUE_M1_M2_V43_2026-12-02.pdf" \
 "$P/validation/rapport_validation_m1_p0_001_20261202.json"

echo '--- Fichiers proposes au commit ---'
git diff --cached --stat
if git diff --cached --quiet; then
 echo 'Rien a committer ; la branche contient deja les documents.'
else
 git commit -m "docs(M2): validation technique M1 vers M2 V4.3 sans refit"
fi

git push -u origin "$BRANCH"
echo "OK : creer la PR sur https://github.com/Hetic-Hackathon-Givaudan-2026-Groupe-22/sillage-ia/compare/main...$BRANCH?expand=1"
