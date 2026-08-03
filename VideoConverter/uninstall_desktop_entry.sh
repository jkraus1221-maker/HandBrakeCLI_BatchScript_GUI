#!/usr/bin/env bash
# Remove only the application-menu integration; project files and settings remain.
set -Eeuo pipefail

DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
rm -f "$DATA_HOME/applications/gpu-video-converter.desktop"
rm -f "$DATA_HOME/icons/hicolor/scalable/apps/gpu-video-converter.svg"
command -v update-desktop-database >/dev/null 2>&1 && \
    update-desktop-database "$DATA_HOME/applications" >/dev/null 2>&1 || true
echo "GPU Video Converter was removed from the application menu."
