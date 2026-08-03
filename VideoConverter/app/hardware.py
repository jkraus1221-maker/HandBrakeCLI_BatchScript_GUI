"""Vendor-neutral video encoder discovery and automatic selection.

HandBrake builds expose only encoders supported by the current operating system,
drivers, and hardware. This module therefore reads ``HandBrakeCLI --help`` and
combines that result with Linux PCI display-adapter discovery. The GUI never
advertises an encoder that HandBrake itself does not report.
"""
from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass, asdict
from typing import Any


def _flags() -> int:
    return subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0


@dataclass(frozen=True)
class EncoderTarget:
    """One selectable encoding engine/device combination."""

    target_id: str
    vendor: str
    device_index: str
    device_name: str
    encoder: str
    codec: str
    bit_depth: int
    hardware: bool
    decode_mode: str = ""

    @property
    def label(self) -> str:
        depth = f" {self.bit_depth}-bit" if self.bit_depth > 8 else ""
        return f"{self.vendor} — {self.device_name} — {self.codec}{depth} ({self.encoder})"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def handbrake_encoders(handbrake_path: str) -> set[str]:
    """Return encoder identifiers printed by the installed HandBrakeCLI."""
    try:
        result = subprocess.run(
            [handbrake_path, "--help"], capture_output=True, text=True,
            timeout=15, creationflags=_flags(), errors="replace",
        )
        text = result.stdout + "\n" + result.stderr
    except Exception:
        return set()
    known = {
        "nvenc_h264", "nvenc_h265", "nvenc_h265_10bit", "nvenc_av1", "nvenc_av1_10bit",
        "qsv_h264", "qsv_h265", "qsv_h265_10bit", "qsv_av1", "qsv_av1_10bit",
        "vce_h264", "vce_h265", "vce_h265_10bit", "vce_av1", "vce_av1_10bit",
        "x264", "x264_10bit", "x265", "x265_10bit", "x265_12bit",
        "svt_av1", "svt_av1_10bit",
    }
    return {name for name in known if re.search(rf"\b{re.escape(name)}\b", text)}


def _linux_adapters() -> list[dict[str, str]]:
    """Return Linux display adapters reported by the standard ``lspci`` tool.

    Encoder availability still comes from HandBrake itself. PCI discovery is
    used only to put a useful device/vendor name in the chooser and therefore
    fails safely on minimal systems where ``lspci`` is not installed.
    """
    if os.name == "nt":
        return []
    try:
        result = subprocess.run(
            ["lspci", "-D", "-nn"], capture_output=True, text=True,
            timeout=10, creationflags=_flags(), errors="replace",
        )
        if result.returncode != 0:
            return []
        adapters: list[dict[str, str]] = []
        display_classes = ("VGA compatible controller", "3D controller", "Display controller")
        for line in result.stdout.splitlines():
            if not any(device_class in line for device_class in display_classes):
                continue
            address, _, description = line.partition(" ")
            _, _, name = description.partition(": ")
            adapters.append({"name": name or description, "pci_address": address})
        return adapters
    except Exception:
        return []


def discover_targets(handbrake_path: str) -> list[EncoderTarget]:
    """Build the selectable list for NVIDIA, Intel, AMD, and CPU encoders."""
    supported = handbrake_encoders(handbrake_path)
    adapters = _linux_adapters()
    targets: list[EncoderTarget] = []

    # NVIDIA indices must match nvidia-smi because NVENC accepts gpu=N.
    try:
        from .gpu import list_gpus
        nvidia = list_gpus()
    except Exception:
        nvidia = []
    for gpu in nvidia:
        for encoder, codec, depth in (
            ("nvenc_h265_10bit", "H.265", 10), ("nvenc_h265", "H.265", 8),
            ("nvenc_h264", "H.264", 8), ("nvenc_av1_10bit", "AV1", 10),
            ("nvenc_av1", "AV1", 8),
        ):
            if encoder in supported:
                targets.append(EncoderTarget(
                    f"nvidia:{gpu['index']}:{encoder}", "NVIDIA", gpu["index"],
                    gpu["name"], encoder, codec, depth, True, "nvdec",
                ))

    # HandBrake/driver chooses the physical QSV or VCN adapter. We still show
    # detected adapter names to make the selected vendor explicit.
    vendor_specs = (
        ("Intel", ("intel",), "qsv", (("qsv_h265_10bit", "H.265", 10), ("qsv_h265", "H.265", 8), ("qsv_h264", "H.264", 8), ("qsv_av1_10bit", "AV1", 10), ("qsv_av1", "AV1", 8))),
        ("AMD", ("amd", "advanced micro devices", "ati"), "", (("vce_h265_10bit", "H.265", 10), ("vce_h265", "H.265", 8), ("vce_h264", "H.264", 8), ("vce_av1_10bit", "AV1", 10), ("vce_av1", "AV1", 8))),
    )
    for vendor, needles, decode_mode, encoders in vendor_specs:
        matching = [a for a in adapters if any(needle in a["name"].lower() for needle in needles)]
        if not matching and any(e[0] in supported for e in encoders):
            matching = [{"name": f"{vendor} hardware encoder"}]
        for index, gpu in enumerate(matching):
            for encoder, codec, depth in encoders:
                if encoder in supported:
                    targets.append(EncoderTarget(
                        f"{vendor.lower()}:{index}:{encoder}", vendor, str(index),
                        gpu["name"], encoder, codec, depth, True, decode_mode,
                    ))

    for encoder, codec, depth in (
        ("x265_10bit", "H.265", 10), ("x265", "H.265", 8),
        ("x264", "H.264", 8), ("svt_av1_10bit", "AV1", 10),
        ("svt_av1", "AV1", 8),
    ):
        if encoder in supported:
            targets.append(EncoderTarget(
                f"cpu:0:{encoder}", "CPU", "0", "Software encoder",
                encoder, codec, depth, False, "",
            ))
    return targets


def recommend_target(targets: list[EncoderTarget], goal: str) -> EncoderTarget | None:
    """Choose an available encoder for the user's stated priority.

    This is a deterministic recommendation, not a claim that one device always
    wins. The optional benchmark action in the GUI can later replace these
    baseline scores with measurements from the user's own computer.
    """
    if not targets:
        return None
    goal = goal.lower()
    scores: dict[str, dict[str, float]] = {
        "NVIDIA": {"balanced": 95, "fastest": 96, "compression": 72, "quality": 78, "power": 78},
        "Intel": {"balanced": 88, "fastest": 92, "compression": 70, "quality": 75, "power": 96},
        "AMD": {"balanced": 84, "fastest": 90, "compression": 68, "quality": 72, "power": 82},
        "CPU": {"balanced": 58, "fastest": 30, "compression": 100, "quality": 100, "power": 35},
    }
    key = {
        "best compression": "compression", "highest quality": "quality",
        "lowest power": "power", "fastest": "fastest", "balanced": "balanced",
    }.get(goal, "balanced")

    def score(target: EncoderTarget) -> float:
        value = scores[target.vendor][key]
        if target.codec == "H.265": value += 5
        if target.bit_depth == 10: value += 3
        if target.codec == "AV1" and key in {"compression", "quality"}: value += 6
        if target.codec == "H.264" and key == "fastest": value += 2
        return value

    return max(targets, key=score)
