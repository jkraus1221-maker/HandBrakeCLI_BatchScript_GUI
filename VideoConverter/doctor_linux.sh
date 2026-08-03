#!/usr/bin/env bash
# Read-only diagnostics for setup, media tools, Python, and GPU acceleration.
set -u

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
FAILED=0

check_command() {
    local label=$1
    shift
    local candidate
    for candidate in "$@"; do
        if command -v "$candidate" >/dev/null 2>&1; then
            printf '[OK]   %-18s %s\n' "$label" "$(command -v "$candidate")"
            return 0
        fi
    done
    printf '[FAIL] %-18s not found\n' "$label"
    FAILED=1
}

echo "GPU Video Converter Linux diagnostics"
echo "Project: $ROOT_DIR"
check_command "Python" python3 python
check_command "HandBrakeCLI" HandBrakeCLI handbrake-cli
check_command "FFmpeg" ffmpeg
check_command "ffprobe" ffprobe
check_command "PCI discovery" lspci

if [[ -x "$ROOT_DIR/.venv/bin/python" ]]; then
    "$ROOT_DIR/.venv/bin/python" -c 'import PySide6, psutil; print("[OK]   Python packages    PySide6 and psutil")' || FAILED=1
else
    echo "[FAIL] Private Python environment is missing; run ./setup_linux.sh"
    FAILED=1
fi

if command -v nvidia-smi >/dev/null 2>&1; then
    nvidia-smi --query-gpu=index,name,driver_version --format=csv,noheader || FAILED=1
fi
if command -v vainfo >/dev/null 2>&1; then
    vainfo 2>&1 | grep -E 'VA-API version|Driver version|VAProfile.*EncSlice' | head -n 20 || true
fi

exit "$FAILED"
