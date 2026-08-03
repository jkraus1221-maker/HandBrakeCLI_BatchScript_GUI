#!/usr/bin/env bash
# Add GPU Video Converter to the current user's Linux application menu.
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
APPLICATION_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICON_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/scalable/apps"
DESKTOP_FILE="$APPLICATION_DIR/gpu-video-converter.desktop"
SKIP_SETUP=0

[[ ${1:-} == "--skip-setup" ]] && SKIP_SETUP=1

if [[ $SKIP_SETUP -eq 0 && ! -x "$ROOT_DIR/.venv/bin/python" ]]; then
    "$ROOT_DIR/setup_linux.sh" --no-desktop
fi

install -d "$APPLICATION_DIR" "$ICON_DIR"
install -m 0644 "$ROOT_DIR/assets/gpu-video-converter.svg" "$ICON_DIR/gpu-video-converter.svg"

{
    echo '[Desktop Entry]'
    echo 'Type=Application'
    echo 'Version=1.0'
    echo 'Name=GPU Video Converter'
    echo 'Comment=Batch video conversion with HandBrakeCLI and hardware encoders'
    printf 'Exec="%s/start_video_converter.sh"\n' "$ROOT_DIR"
    printf 'Path=%s\n' "$ROOT_DIR"
    echo 'Icon=gpu-video-converter'
    echo 'Terminal=false'
    echo 'Categories=AudioVideo;Video;Utility;'
    echo 'Keywords=video;convert;handbrake;ffmpeg;gpu;'
    echo 'StartupNotify=true'
} > "$DESKTOP_FILE"

chmod 0644 "$DESKTOP_FILE"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPLICATION_DIR" >/dev/null 2>&1 || true
echo "Installed desktop entry: $DESKTOP_FILE"
