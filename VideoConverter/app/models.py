"""Shared data models used by the queue, validator, database, and GUI."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any
import uuid


@dataclass
class MediaInfo:
    """Important source/output properties collected with ffprobe."""

    duration: float = 0.0
    width: int = 0
    height: int = 0
    fps: float = 0.0
    video_codec: str = ""
    audio_tracks: int = 0
    subtitle_tracks: int = 0
    chapters: int = 0
    hdr: str = "Unknown"
    bit_rate: int = 0
    frame_count: int = 0


@dataclass
class Job:
    """One video conversion and all state needed to resume it later."""

    source: str
    output: str = ""
    job_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    status: str = "Queued"
    progress: float = 0.0
    fps: float = 0.0
    eta: str = "--"
    error: str = ""
    preset: str = "Movies"
    source_size: int = 0
    output_size: int = 0
    saved_bytes: int = 0
    source_info: dict[str, Any] = field(default_factory=dict)
    output_info: dict[str, Any] = field(default_factory=dict)
    validation: dict[str, Any] = field(default_factory=dict)
    replace_ready: bool = False
    cancelled: bool = False
    gpu_index: str = "0"
    gpu_name: str = ""
    encoder_target_id: str = ""
    encoder_vendor: str = "NVIDIA"
    encoder_name: str = "nvenc_h265_10bit"
    hardware_decode: str = "nvdec"

    @property
    def name(self) -> str:
        return Path(self.source).name

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Job":
        known = {field.name for field in cls.__dataclass_fields__.values()}
        return cls(**{key: value for key, value in data.items() if key in known})
