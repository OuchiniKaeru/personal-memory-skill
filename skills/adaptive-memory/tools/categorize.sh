#!/bin/bash
# ================================================================================
# Triage Engine Wrapper (categorize.sh)
# ================================================================================
set -e

# Resolve script directory (MSYS compatible)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"

# Run python script using uv run in the project root to ensure virtual env is loaded
cd "$PROJECT_ROOT"
uv run python "$SCRIPT_DIR/categorize.py" "$@"
