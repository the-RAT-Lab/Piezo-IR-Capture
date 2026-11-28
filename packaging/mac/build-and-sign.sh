#!/bin/bash
# Adapted from Puke's macOS packaging scripts.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"

# Optional local configuration contains identity and profile names.
if [ -f "$SCRIPT_DIR/signing.env" ]; then
    set -a
    source "$SCRIPT_DIR/signing.env"
    set +a
fi

exec "${PIEZO_PYTHON:-$ROOT/.venv/bin/python}" "$SCRIPT_DIR/package.py" "$@"
