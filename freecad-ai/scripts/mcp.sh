#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
exec .mcp-venv/bin/python mcp_server/server.py "$@"
