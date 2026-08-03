from __future__ import annotations

import subprocess
import unittest
from unittest.mock import patch

from app.hardware import EncoderTarget, _linux_adapters, recommend_target


class LinuxAdapterTests(unittest.TestCase):
    @patch("app.hardware.subprocess.run")
    def test_parses_display_adapters_and_ignores_other_pci_devices(self, run) -> None:
        run.return_value = subprocess.CompletedProcess(
            args=["lspci"],
            returncode=0,
            stdout=(
                "0000:00:02.0 VGA compatible controller: Intel Corporation Arc Graphics [8086:56a0]\n"
                "0000:01:00.0 3D controller: NVIDIA Corporation Device [10de:2684]\n"
                "0000:02:00.0 Audio device: Advanced Micro Devices, Inc. Device [1002:ab30]\n"
            ),
            stderr="",
        )

        adapters = _linux_adapters()

        self.assertEqual(2, len(adapters))
        self.assertIn("Intel Corporation", adapters[0]["name"])
        self.assertEqual("0000:01:00.0", adapters[1]["pci_address"])

    @patch("app.hardware.subprocess.run", side_effect=FileNotFoundError)
    def test_missing_lspci_is_safe(self, run) -> None:
        self.assertEqual([], _linux_adapters())


class RecommendationTests(unittest.TestCase):
    def test_fastest_prefers_hardware(self) -> None:
        targets = [
            EncoderTarget("cpu", "CPU", "0", "CPU", "x265_10bit", "H.265", 10, False),
            EncoderTarget("nvidia", "NVIDIA", "0", "GPU", "nvenc_h265_10bit", "H.265", 10, True),
        ]
        self.assertEqual("nvidia", recommend_target(targets, "Fastest").target_id)


if __name__ == "__main__":
    unittest.main()
