#!/bin/bash
# ================================================================================
# Memory Retriever Wrapper (retrieve.sh)
# ================================================================================
set -e

# Resolve script directory (MSYS compatible)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"

# Run python script using uv run in the project root
cd "$PROJECT_ROOT"
uv run python "$SCRIPT_DIR/retrieve.py" "$@"
