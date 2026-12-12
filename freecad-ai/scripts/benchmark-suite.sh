#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
if [[ $# -eq 0 ]]; then
    echo "Usage: $0 models/adapter1 [models/adapter2 ...]" >&2
    exit 2
fi
flags=()
for adapter in "$@"; do
    [[ -d "$adapter" ]] || { echo "Missing adapter: $adapter" >&2; exit 2; }
    flags+=(--adapter "$adapter")
done
mkdir -p logs
out="$(mktemp -d "$root/logs/cad-suite.XXXXXXXX")"
echo "Suite logs: $out"
bash scripts/fc-python.sh benchmarks/suite.py self-test --output "$out/preflight"
.train-venv/bin/python benchmarks/suite.py infer --output "$out/responses" "${flags[@]}"
bash scripts/fc-python.sh benchmarks/suite.py score --responses "$out/responses" --output "$out/evaluation"
echo "Suite report: $out/evaluation/report.json"
