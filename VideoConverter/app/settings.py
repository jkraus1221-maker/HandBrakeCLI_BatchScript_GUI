"""Persistent JSON settings, presets, and queue helpers."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = APP_DIR / "config"
PRESET_DIR = APP_DIR / "presets"
CONFIG_DIR.mkdir(exist_ok=True)
PRESET_DIR.mkdir(exist_ok=True)
SETTINGS_FILE = CONFIG_DIR / "settings.json"
AUTOSAVE_QUEUE = CONFIG_DIR / "unfinished_queue.json"
TOOL_PATHS_FILE = APP_DIR / "tool_paths.json"

DEFAULT_SETTINGS: dict[str, Any] = {
    "handbrake_path": "HandBrakeCLI.exe",
    "ffmpeg_path": "ffmpeg.exe",
    "ffprobe_path": "ffprobe.exe",
    "output_folder": "",
    "collision_mode": "Rename",
    "mirror_folders": False,
    "backup_folder": str(APP_DIR / "backups"),
    "keep_backups": True,
    "duration_tolerance_seconds": 2.0,
    "duration_tolerance_percent": 0.5,
    "decode_test": True,
    "last_preset": "Movies",
    "gpu_index": "0",
    "gpu_uuid": "",
    "gpu_name": "",
    "encoder_target_id": "auto",
    "auto_encoder_goal": "Balanced",
}

DEFAULT_PRESETS = {
    "Movies": {"encoder": "auto", "quality": 20, "preset": "medium", "container": "mkv"},
    "TV Shows": {"encoder": "auto", "quality": 21, "preset": "medium", "container": "mkv"},
    "Anime": {"encoder": "auto", "quality": 18, "preset": "slow", "container": "mkv"},
    "4K HDR": {"encoder": "auto", "quality": 19, "preset": "slow", "container": "mkv"},
    "Blu-ray Archive": {"encoder": "auto", "quality": 17, "preset": "slow", "container": "mkv"},
    "YouTube": {"encoder": "auto", "quality": 20, "preset": "medium", "container": "mp4"},
}


def load_json(path: Path, default: Any) -> Any:
    """Load JSON safely, returning ``default`` for missing or invalid files."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def save_json(path: Path, value: Any) -> None:
    """Write JSON atomically so an interrupted save cannot corrupt settings."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2), encoding="utf-8")
    temporary.replace(path)


def load_settings() -> dict[str, Any]:
    """Load user settings and installer-discovered executable paths.

    ``setup.ps1`` writes ``tool_paths.json`` with absolute paths to the media
    tools it installed or discovered. Applying that file before the editable
    user settings gives the application reliable defaults while still allowing
    paths to be changed later from the GUI.
    """
    settings = DEFAULT_SETTINGS.copy()
    tool_paths = load_json(TOOL_PATHS_FILE, {})
    if isinstance(tool_paths, dict):
        for key in ("handbrake_path", "ffmpeg_path", "ffprobe_path"):
            value = tool_paths.get(key)
            if isinstance(value, str) and value:
                settings[key] = value
    settings.update(load_json(SETTINGS_FILE, {}))
    return settings


def save_settings(settings: dict[str, Any]) -> None:
    save_json(SETTINGS_FILE, settings)


def ensure_presets() -> None:
    """Create built-in preset files without overwriting user customizations."""
    for name, values in DEFAULT_PRESETS.items():
        path = PRESET_DIR / f"{name}.json"
        if not path.exists():
            save_json(path, values)


def load_presets() -> dict[str, dict[str, Any]]:
    """Read every JSON preset from the per-user preset directory."""
    ensure_presets()
    presets: dict[str, dict[str, Any]] = {}
    for path in sorted(PRESET_DIR.glob("*.json")):
        values = load_json(path, None)
        if isinstance(values, dict):
            presets[path.stem] = values
    return presets
