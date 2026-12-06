#!/bin/sh
# Synchronise le dépôt vers l'hôte de déploiement.
# Cible : une ligne dans rsync.local.conf (gitignoré), modèle dans rsync.example.conf.
# Usage : ./rsync.sh [options rsync supplémentaires, ex. -n --itemize-changes]

set -eu

repo_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
target=$(cat "$repo_dir/rsync.local.conf")  # échoue si la cible n'est pas configurée

# .env exclu : jamais envoyé, et protégé du --delete côté hôte.
# *.local.* envoyés et protégés : un fichier propre à l'hôte survit au --delete.
rsync -az --delete --inplace \
  --exclude '.git/' \
  --exclude '.env' \
  --exclude 'rsync.local.conf' \
  --filter 'P *.local.*' \
  --exclude 'lab/' \
  --exclude '.claude/' \
  --exclude 'node_modules/' \
  --exclude 'dist/' \
  --exclude '__pycache__/' \
  --exclude '.pytest_cache/' \
  --exclude '.ruff_cache/' \
  "$@" \
  "$repo_dir/" \
  "$target"
