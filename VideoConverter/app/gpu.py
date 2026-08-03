"""NVIDIA GPU discovery and live monitoring.

The GUI uses this module for two separate jobs:
1. Discover every installed NVIDIA GPU so the user can choose one.
2. Poll only the selected GPU for utilization, encoder load, VRAM, temperature,
   fan speed, clock speed, and power draw.

All functions fail safely and return empty results when NVIDIA drivers or
``nvidia-smi`` are unavailable.
"""
from __future__ import annotations

import csv
import io
import os
import subprocess
from typing import Any


def _flags() -> int:
    """Return platform-specific subprocess flags (zero on Linux)."""
    return subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


def list_gpus() -> list[dict[str, str]]:
    """Return installed NVIDIA GPUs with stable identifiers.

    ``index`` is what HandBrake's ``--encopts gpu=<index>`` expects. ``uuid`` is
    stored as a secondary identifier because it is more stable than display
    order and is useful for diagnostics/history.
    """
    command = [
        "nvidia-smi",
        "--query-gpu=index,uuid,name,memory.total,driver_version",
        "--format=csv,noheader,nounits",
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=4,
            creationflags=_flags(),
        )
        if result.returncode != 0:
            return []
        rows = csv.reader(io.StringIO(result.stdout))
        keys = ["index", "uuid", "name", "memory_total", "driver_version"]
        return [dict(zip(keys, [value.strip() for value in row])) for row in rows]
    except Exception:
        return []


def read_gpu(index: str | int = 0) -> dict[str, str]:
    """Read live statistics for one GPU index."""
    fields = (
        "utilization.gpu,utilization.encoder,utilization.decoder,"
        "memory.used,memory.total,temperature.gpu,power.draw,clocks.gr,fan.speed"
    )
    command = [
        "nvidia-smi",
        "-i",
        str(index),
        f"--query-gpu={fields}",
        "--format=csv,noheader,nounits",
    ]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=3,
            creationflags=_flags(),
        )
        if result.returncode != 0:
            return {}
        values = next(csv.reader(io.StringIO(result.stdout)))
        keys = [
            "gpu", "encoder", "decoder", "memory_used", "memory_total",
            "temperature", "power", "clock", "fan",
        ]
        return dict(zip(keys, [value.strip() for value in values]))
    except Exception:
        return {}
