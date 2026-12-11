#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p knowledge
for repo in FreeCAD-documentation FreeCAD-macros; do
  if [[ ! -d knowledge/$repo/.git ]]; then git clone --depth 1 "https://github.com/FreeCAD/$repo.git" "knowledge/$repo"; fi
  git -C "knowledge/$repo" rev-parse HEAD > "knowledge/$repo.commit"
done
printf 'Source repositories fetched; review licensing and provenance before training or redistribution.\n'
