#!/usr/bin/env bash
# Regenerate docs/images from a fresh demo (see ops/screenshots.py).
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
DEMO_HOME="$(mktemp -d)"
trap 'kill "$PID" 2>/dev/null || true; rm -rf "$DEMO_HOME"' EXIT
CRM_DEMO_HOME="$DEMO_HOME" "$REPO/.venv/bin/crm" demo --reset --no-open >/dev/null 2>&1 &
PID=$!
"$REPO/.venv/bin/python" "$REPO/ops/screenshots.py" "$REPO/docs/images" "$DEMO_HOME"
