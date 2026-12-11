#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../src/FreeCAD"
export PATH="$HOME/.pixi/bin:$PATH"
exec pixi run freecad
