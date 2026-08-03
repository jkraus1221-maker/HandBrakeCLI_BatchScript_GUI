#!/usr/bin/env bash
# One-command launcher. First run performs dependency setup automatically.
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
VENV_PYTHON="$ROOT_DIR/.venv/bin/python"

if [[ ! -x "$VENV_PYTHON" || ! -f "$ROOT_DIR/tool_paths.json" ]]; then
    echo "First launch: installing and verifying required software."
    "$ROOT_DIR/setup_linux.sh"
fi

cd "$ROOT_DIR"
exec "$VENV_PYTHON" "$ROOT_DIR/main.py" "$@"
