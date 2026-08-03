#!/usr/bin/env bash
# Install and verify every dependency required by GPU Video Converter on Linux.
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
VENV_DIR="$ROOT_DIR/.venv"
VENV_PYTHON="$VENV_DIR/bin/python"
LOG_FILE="$ROOT_DIR/setup.log"
REPAIR=0
INSTALL_DESKTOP=1

for argument in "$@"; do
    case "$argument" in
        --repair) REPAIR=1 ;;
        --no-desktop) INSTALL_DESKTOP=0 ;;
        *) echo "Unknown option: $argument" >&2; exit 2 ;;
    esac
done

touch "$LOG_FILE"
exec > >(tee -a "$LOG_FILE") 2>&1

step() { printf '\n==> %s\n' "$1"; }
warn() { printf 'WARNING: %s\n' "$1" >&2; }
fail() { printf 'ERROR: %s\n' "$1" >&2; exit 1; }

run_as_root() {
    if [[ ${EUID:-$(id -u)} -eq 0 ]]; then
        "$@"
    elif command -v sudo >/dev/null 2>&1; then
        sudo "$@"
    else
        fail "Administrator access is required. Install sudo or run the displayed package command as root."
    fi
}

try_as_root() {
    if [[ ${EUID:-$(id -u)} -eq 0 ]]; then
        "$@"
    elif command -v sudo >/dev/null 2>&1; then
        sudo "$@"
    else
        return 1
    fi
}

command_path() {
    local candidate
    for candidate in "$@"; do
        if command -v "$candidate" >/dev/null 2>&1; then
            command -v "$candidate"
            return 0
        fi
    done
    return 1
}

install_linux_packages() {
    step "Installing Linux system packages"

    if command -v apt-get >/dev/null 2>&1; then
        run_as_root apt-get update
        run_as_root apt-get install -y \
            python3 python3-venv python3-pip ffmpeg handbrake-cli \
            pciutils vainfo xdg-utils desktop-file-utils
    elif command -v dnf >/dev/null 2>&1; then
        run_as_root dnf install -y \
            python3 python3-pip pciutils libva-utils xdg-utils desktop-file-utils
        run_as_root dnf install -y ffmpeg || run_as_root dnf install -y ffmpeg-free
        run_as_root dnf install -y handbrake-cli || run_as_root dnf install -y HandBrake-cli || \
            fail "HandBrakeCLI was not available. Enable a repository providing HandBrakeCLI, then rerun setup."
    elif command -v pacman >/dev/null 2>&1; then
        run_as_root pacman -Sy --needed --noconfirm \
            python python-pip ffmpeg handbrake-cli pciutils libva-utils \
            xdg-utils desktop-file-utils
    elif command -v zypper >/dev/null 2>&1; then
        run_as_root zypper --non-interactive install \
            python3 python3-pip ffmpeg handbrake-cli pciutils libva-utils \
            xdg-utils desktop-file-utils
    else
        fail "Unsupported package manager. Install Python 3, HandBrakeCLI, FFmpeg/ffprobe, pciutils, and xdg-utils, then rerun setup."
    fi
}

install_qt_runtime() {
    step "Checking common Qt display runtime libraries"
    if command -v apt-get >/dev/null 2>&1; then
        try_as_root apt-get install -y \
            libegl1 libgl1 libxkbcommon-x11-0 libxcb-cursor0 libxcb-xinerama0 || \
            warn "Some optional Qt/XCB runtime packages could not be installed. The PySide6 readiness check will verify whether they are needed."
    elif command -v dnf >/dev/null 2>&1; then
        try_as_root dnf install -y libxcb libxkbcommon-x11 mesa-libGL mesa-libEGL || \
            warn "Some optional Qt/XCB runtime packages could not be installed."
    elif command -v pacman >/dev/null 2>&1; then
        try_as_root pacman -S --needed --noconfirm libxcb libxkbcommon-x11 libglvnd || \
            warn "Some optional Qt/XCB runtime packages could not be installed."
    elif command -v zypper >/dev/null 2>&1; then
        try_as_root zypper --non-interactive install \
            libxcb1 libxkbcommon-x11-0 Mesa-libGL1 Mesa-libEGL1 || \
            warn "Some optional Qt/XCB runtime packages could not be installed."
    fi
}

install_gpu_runtime() {
    local pci_text
    pci_text="$(lspci 2>/dev/null || true)"
    [[ -z "$pci_text" ]] && return 0

    step "Checking graphics media-driver packages"
    if grep -qi intel <<<"$pci_text"; then
        if command -v apt-get >/dev/null 2>&1; then
            try_as_root apt-get install -y intel-media-va-driver || warn "The Intel VA-API media driver package was not available."
        elif command -v dnf >/dev/null 2>&1; then
            try_as_root dnf install -y intel-media-driver || warn "The Intel media driver package was not available."
        elif command -v pacman >/dev/null 2>&1; then
            try_as_root pacman -S --needed --noconfirm intel-media-driver || warn "The Intel media driver package was not available."
        elif command -v zypper >/dev/null 2>&1; then
            try_as_root zypper --non-interactive install intel-media-driver || warn "The Intel media driver package was not available."
        fi
    fi

    if grep -Eqi 'AMD|Advanced Micro Devices|ATI' <<<"$pci_text"; then
        if command -v apt-get >/dev/null 2>&1; then
            try_as_root apt-get install -y mesa-va-drivers || warn "The Mesa VA-API driver package was not available."
        elif command -v dnf >/dev/null 2>&1; then
            try_as_root dnf install -y mesa-va-drivers || warn "The Mesa VA-API driver package was not available."
        elif command -v pacman >/dev/null 2>&1; then
            try_as_root pacman -S --needed --noconfirm libva-mesa-driver || warn "The Mesa VA-API driver package was not available."
        elif command -v zypper >/dev/null 2>&1; then
            try_as_root zypper --non-interactive install Mesa-libva || warn "The Mesa VA-API driver package was not available."
        fi
    fi

    if grep -qi nvidia <<<"$pci_text" && ! command -v nvidia-smi >/dev/null 2>&1; then
        warn "NVIDIA hardware was detected. Install the proprietary driver recommended by your distribution to enable NVENC; setup will not replace graphics drivers automatically."
    fi
}

required_commands_present() {
    local python_path
    python_path="$(command_path python3 python)" || return 1
    "$python_path" -c 'import venv' >/dev/null 2>&1 &&
    command_path HandBrakeCLI handbrake-cli >/dev/null 2>&1 &&
    command_path ffmpeg >/dev/null 2>&1 &&
    command_path ffprobe >/dev/null 2>&1 &&
    command_path lspci >/dev/null 2>&1 &&
    command_path xdg-open >/dev/null 2>&1 &&
    command_path update-desktop-database >/dev/null 2>&1
}

step "GPU Video Converter Linux setup"
printf 'Project: %s\n' "$ROOT_DIR"

if [[ $REPAIR -eq 1 ]] || ! required_commands_present; then
    install_linux_packages
else
    echo "Required system commands are already installed."
fi

install_qt_runtime
install_gpu_runtime

PYTHON_PATH="$(command_path python3 python)" || fail "Python 3 was not found after package installation."
HANDBRAKE_PATH="$(command_path HandBrakeCLI handbrake-cli)" || fail "HandBrakeCLI was not found after package installation."
FFMPEG_PATH="$(command_path ffmpeg)" || fail "FFmpeg was not found after package installation."
FFPROBE_PATH="$(command_path ffprobe)" || fail "ffprobe was not found after package installation."

step "Creating the private Python environment"
if [[ $REPAIR -eq 1 && -d "$VENV_DIR" ]]; then
    mv "$VENV_DIR" "$VENV_DIR.repair-backup-$(date +%Y%m%d-%H%M%S)"
fi
"$PYTHON_PATH" -m venv "$VENV_DIR" || fail "Python could not create a virtual environment. Install the distribution's python3-venv package and rerun setup."
"$VENV_PYTHON" -m pip install --upgrade pip wheel
"$VENV_PYTHON" -m pip install -r "$ROOT_DIR/requirements.txt"

step "Recording discovered tool locations"
HANDBRAKE_PATH="$HANDBRAKE_PATH" FFMPEG_PATH="$FFMPEG_PATH" FFPROBE_PATH="$FFPROBE_PATH" \
ROOT_DIR="$ROOT_DIR" "$VENV_PYTHON" - <<'PY'
import json
import os
from pathlib import Path

root = Path(os.environ["ROOT_DIR"])
paths = {
    "handbrake_path": os.environ["HANDBRAKE_PATH"],
    "ffmpeg_path": os.environ["FFMPEG_PATH"],
    "ffprobe_path": os.environ["FFPROBE_PATH"],
}
(root / "tool_paths.json").write_text(json.dumps(paths, indent=2) + "\n", encoding="utf-8")
PY

step "Running readiness checks"
"$VENV_PYTHON" -c 'import PySide6, psutil; print("Python GUI dependencies: ready")'
"$HANDBRAKE_PATH" --version | sed -n '1,2p'
"$FFPROBE_PATH" -version | sed -n '1p'
"$VENV_PYTHON" -m compileall -q "$ROOT_DIR/app" "$ROOT_DIR/main.py"

if command -v nvidia-smi >/dev/null 2>&1; then
    nvidia-smi --query-gpu=index,name,driver_version --format=csv,noheader || \
        warn "nvidia-smi is installed but could not query an NVIDIA GPU."
elif lspci 2>/dev/null | grep -qi nvidia; then
    warn "An NVIDIA GPU was detected, but nvidia-smi is missing. Install the recommended NVIDIA driver for your distribution to enable NVENC."
fi

if command -v vainfo >/dev/null 2>&1; then
    vainfo >/dev/null 2>&1 || warn "VA-API diagnostics could not initialize. Intel/AMD hardware encoding may require updated graphics drivers or render-group access."
fi

if [[ $INSTALL_DESKTOP -eq 1 ]]; then
    "$ROOT_DIR/install_desktop_entry.sh" --skip-setup
fi

step "Setup complete"
echo "Start the application with: $ROOT_DIR/start_video_converter.sh"
echo "Detailed setup output: $LOG_FILE"
