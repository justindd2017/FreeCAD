#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
export PATH="$HOME/.pixi/bin:$PATH"
cd "$root/src/FreeCAD"
pixi run configure
pixi run cmake --build build/relWithDebInfo --parallel "${1:-8}"
cd "$root"
scripts/fc-python.sh tests/cad_smoke.py
