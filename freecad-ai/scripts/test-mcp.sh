#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
.mcp-venv/bin/python tests/mcp_smoke.py
