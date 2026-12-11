#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
export PATH="$HOME/.pixi/bin:$PATH"
fc="$root/src/FreeCAD"
build="$fc/build/relWithDebInfo"
[[ -d "$build" ]] || { echo 'FreeCAD has not been built.' >&2; exit 1; }
# The Python ABI must match the FreeCAD Pixi environment, not the training venv.
export PYTHONPATH="$build/lib:$build/bin:$build/Mod"
export LD_LIBRARY_PATH="$build/lib:$build/bin${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export QT_QPA_PLATFORM="${QT_QPA_PLATFORM:-offscreen}"
# Absolute script paths preserve caller cwd even if Pixi changes it.
script=$(realpath "$1"); shift
cd "$fc"
exec pixi run --manifest-path "$fc/pixi.toml" python "$script" "$@"
