"""Media inspection, validation, and safe original replacement."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any

from .models import MediaInfo


def _rate(value: str | None) -> float:
    if not value or value == "0/0":
        return 0.0
    try:
        numerator, denominator = value.split("/", 1)
        return float(numerator) / float(denominator)
    except (ValueError, ZeroDivisionError):
        return 0.0


def probe(path: str, ffprobe: str) -> MediaInfo:
    """Return normalized media information from ffprobe JSON output."""
    command = [ffprobe, "-v", "error", "-show_streams", "-show_format", "-show_chapters", "-of", "json", path]
    result = subprocess.run(command, capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "ffprobe could not read the file")
    data = json.loads(result.stdout)
    streams = data.get("streams", [])
    video = next((item for item in streams if item.get("codec_type") == "video"), {})
    audio = [item for item in streams if item.get("codec_type") == "audio"]
    subtitles = [item for item in streams if item.get("codec_type") == "subtitle"]
    color_transfer = str(video.get("color_transfer", "")).lower()
    hdr = "HDR" if color_transfer in {"smpte2084", "arib-std-b67"} else "SDR"
    return MediaInfo(
        duration=float(data.get("format", {}).get("duration") or 0),
        width=int(video.get("width") or 0),
        height=int(video.get("height") or 0),
        fps=_rate(video.get("avg_frame_rate") or video.get("r_frame_rate")),
        video_codec=str(video.get("codec_name") or ""),
        audio_tracks=len(audio),
        subtitle_tracks=len(subtitles),
        chapters=len(data.get("chapters", [])),
        hdr=hdr,
        bit_rate=int(data.get("format", {}).get("bit_rate") or 0),
        frame_count=int(video.get("nb_frames") or 0),
    )


def decode_test(path: str, ffmpeg: str) -> tuple[bool, str]:
    """Decode the complete file without writing output to detect corruption."""
    command = [ffmpeg, "-v", "error", "-i", path, "-map", "0", "-f", "null", "-"]
    result = subprocess.run(command, capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    message = result.stderr.strip()
    return result.returncode == 0 and not message, message


def validate(source: MediaInfo, output: MediaInfo, settings: dict[str, Any]) -> dict[str, Any]:
    """Compare properties that should survive transcoding.

    Codec and bitrate are intentionally not equality checks because changing them
    is the purpose of conversion.
    """
    tolerance = max(
        float(settings.get("duration_tolerance_seconds", 2.0)),
        source.duration * float(settings.get("duration_tolerance_percent", 0.5)) / 100.0,
    )
    checks = {
        "duration": abs(source.duration - output.duration) <= tolerance,
        "resolution": (source.width, source.height) == (output.width, output.height),
        "frame_rate": abs(source.fps - output.fps) <= 0.05 or not source.fps or not output.fps,
        "aspect_ratio": source.width * output.height == output.width * source.height,
        "audio_tracks": output.audio_tracks >= source.audio_tracks,
        "subtitle_tracks": output.subtitle_tracks >= source.subtitle_tracks,
        "chapters": output.chapters >= source.chapters,
        "hdr": source.hdr == output.hdr,
    }
    checks["passed"] = all(checks.values())
    checks["duration_difference_seconds"] = round(abs(source.duration - output.duration), 3)
    checks["duration_tolerance_seconds"] = round(tolerance, 3)
    return checks


def safe_replace(source: Path, converted: Path, backup_folder: Path, keep_backup: bool) -> Path | None:
    """Replace an original only after validation, with automatic rollback.

    The converted file is renamed to the exact original filename and extension so
    media-library paths remain unchanged. A backup is retained unless disabled.
    """
    backup_folder.mkdir(parents=True, exist_ok=True)
    backup = backup_folder / source.name
    counter = 1
    while backup.exists():
        backup = backup_folder / f"{source.stem}_{counter}{source.suffix}"
        counter += 1
    source.replace(backup)
    try:
        converted.replace(source)
    except Exception:
        backup.replace(source)
        raise
    if not keep_backup:
        backup.unlink(missing_ok=True)
        return None
    return backup
