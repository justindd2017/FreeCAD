#!/usr/bin/env bash
set -euo pipefail
ref=26.3; jobs=8; skip_training=0; skip_build=0
while (($#)); do case "$1" in --ref) ref="$2"; shift 2;; --jobs) jobs="$2"; shift 2;; --skip-training) skip_training=1; shift;; --skip-build) skip_build=1; shift;; *) echo "Unknown argument: $1" >&2; exit 2;; esac; done
[[ $jobs =~ ^[0-9]+$ ]] && (( jobs >= 1 && jobs <= 64 )) || exit 2
[[ $EUID != 0 ]] || { echo 'Run as your regular WSL user, not root.'; exit 1; }
source_dir="$(cd "$(dirname "$0")/.." && pwd)"
root="$HOME/freecad-ai"
mkdir -p "$root"/{logs,data,models,workspace,src}
exec > >(tee -a "$root/logs/setup.log") 2>&1
sudo apt-get update
sudo apt-get install -y git curl ca-certificates build-essential python3 python3-venv rsync xvfb libgl1 libegl1 libxkbcommon0 libxcb-cursor0 libsm6 libice6
if [[ "$source_dir" != "$root" ]]; then
  # Never overwrite a local source file on a rerun. New package files are copied.
  rsync -a --ignore-existing --exclude='.git' "$source_dir/" "$root/"
fi
cd "$root"
chmod +x scripts/*.sh
if [[ "$skip_build" == 0 ]]; then
  if [[ ! -x "$HOME/.pixi/bin/pixi" ]] && ! command -v pixi >/dev/null; then
    installer=$(mktemp); curl -fsSL https://pixi.sh/install.sh -o "$installer"; bash "$installer"; rm -f "$installer"
  fi
  export PATH="$HOME/.pixi/bin:$PATH"
  fc="$root/src/FreeCAD"
  if [[ ! -d "$fc/.git" ]]; then git clone --branch "$ref" --recurse-submodules https://github.com/FreeCAD/FreeCAD.git "$fc"; fi
  cd "$fc"
  # Do not reset, pull, or overwrite a developer's local changes.
  requested=$(git rev-parse "$ref^{commit}" 2>/dev/null || true)
  [[ -n "$requested" && $(git rev-parse HEAD) == "$requested" ]] || { echo "Existing FreeCAD checkout differs from requested $ref; preserve it and select its current ref or use a new checkout."; exit 1; }
  git submodule update --init --recursive
  git rev-parse HEAD > "$root/logs/freecad-commit.txt"
  pixi --version
  pixi run configure
  pixi run cmake --build build/relWithDebInfo --parallel "$jobs"
  cd "$root"
  scripts/fc-python.sh tests/cad_smoke.py
fi
python3 -m venv "$root/.mcp-venv"
"$root/.mcp-venv/bin/python" -m pip install --upgrade pip
"$root/.mcp-venv/bin/python" -m pip install 'mcp>=1.12,<2'
"$root/.mcp-venv/bin/python" -m pip freeze > logs/mcp-requirements.lock.txt
if [[ "$skip_training" == 0 ]]; then
  python3 -m venv "$root/.train-venv"
  py="$root/.train-venv/bin/python"
  "$py" -m pip install --upgrade pip
  "$py" -m pip install torch==2.8.0 --index-url https://download.pytorch.org/whl/cu128
  "$py" -m pip install -r training/requirements.txt
  "$py" -m pip check
  "$py" -m pip freeze > logs/training-requirements.lock.txt
  "$py" training/gpu_probe.py
fi
if [[ "$skip_build" == 0 ]]; then
  bash scripts/finish-setup.sh
else
  printf '\nEnvironment setup finished (CAD build and final checks skipped). Project: %s\n' "$root"
fi
