# Git - branche et Pull Request

Creer une branche a partir de votre branche locale actuelle de M3, sans
remplacer M2 et sans perdre les modifications historiques :

```bash
cd ~/Projects/Givaudan/sillage-ia
py -3.12 M3/release_final_20261202/scripts/verify_bundle.py
py -3.12 M3/release_final_20261202/scripts/archive_local.py --archive-raw-local

git switch -c feat/m3-final-archive-agent-v1
# Ajouter uniquement l'archive et le nouvel agent
# Les copies brutes private_raw sont ignorees
git add M3/release_final_20261202 agent_v1

git diff --cached --stat
git diff --cached --name-only

git commit -m "release(m3): archive finale TEST23 et premier agent documentaire"
git push -u origin feat/m3-final-archive-agent-v1
```

Le commit ne doit pas contenir un document dont les droits de redistribution
ne sont pas clairs, ni des cles API. Verifier `git diff --cached --name-only`.

Titre PR : `release(M3): TEST23 scelle, archive scientifique et premier agent RAG`

Dans la description, reconnaitre explicitement l'echec du 5e critere
precision essoufflement (63.75 % < 80 %) et l'absence de documents OFF/CAA
televerses ; ne pas presenter le prototype RAG comme valide en production.
