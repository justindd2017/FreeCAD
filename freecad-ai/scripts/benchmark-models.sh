#!/usr/bin/env bash
# Run both models with identical prompts, then compare in isolated FreeCAD.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"
adapter="${1:-models/smoke}"
base="${2:-Qwen/Qwen2.5-Coder-7B-Instruct}"
[[ -d "$adapter" ]] || { echo "Adapter directory not found: $adapter" >&2; exit 2; }
mkdir -p logs
out="$(mktemp -d "$root/logs/model-benchmark.XXXXXXXX")"
echo "Benchmark logs: $out"
# Fail before spending GPU time if the sandbox or reference model is broken.
bash scripts/fc-python.sh benchmarks/evaluate.py self-test --output "$out/preflight"
prompt="$(.train-venv/bin/python benchmarks/evaluate.py prompt)"
.train-venv/bin/python training/infer.py --base-model "$base" "$prompt" \
    > "$out/base.txt" 2> "$out/base-inference.stderr.txt"
.train-venv/bin/python training/infer.py --adapter "$adapter" "$prompt" \
    > "$out/adapter.txt" 2> "$out/adapter-inference.stderr.txt"
bash scripts/fc-python.sh benchmarks/evaluate.py compare \
    --base-response "$out/base.txt" --adapter-response "$out/adapter.txt" \
    --output "$out/evaluation"
echo "Final report: $out/evaluation/report.json"
