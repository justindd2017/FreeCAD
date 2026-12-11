#!/usr/bin/env bash
# Run only after the CAD engine and Python environments have been installed.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
mkdir -p logs data
# Validate the argument parser independently before invoking the CAD engine.
python3 cad/generate.py --help >/dev/null
scripts/fc-python.sh cad/generate.py --help >/dev/null
scripts/fc-python.sh tests/cad_smoke.py
# Preserve any existing dataset until a complete replacement is ready.
staging=$(mktemp -d "$root/data/.starter-build.XXXXXX")
echo "Generating dataset in $staging"
if ! scripts/fc-python.sh cad/generate.py --count 100 --output "$staging"; then
    echo "Generation failed; diagnostics and partial output retained in $staging" >&2
    exit 1
fi
[[ -s "$staging/train.jsonl" && -s "$staging/eval.jsonl" && ! -s "$staging/failures.jsonl" ]] || { echo "Incomplete dataset retained at $staging" >&2; exit 1; }
if [[ -e data/starter ]]; then
    backup=$(mktemp -d "$root/data/.starter-backup.XXXXXX")
    mv data/starter "$backup/starter"
    echo "Prior starter dataset preserved at $backup/starter"
fi
mv "$staging" data/starter
scripts/test-mcp.sh
printf '\nSetup finished. Project: %s\n' "$root"
