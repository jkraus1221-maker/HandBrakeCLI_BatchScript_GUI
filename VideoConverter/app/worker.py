"""Background HandBrake conversion worker.

The worker owns the HandBrake process and emits Qt signals instead of touching
widgets directly. That keeps the interface responsive and avoids cross-thread
GUI crashes. It also handles pause, resume, cancel, validation, and selected-GPU
routing.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import subprocess

import psutil
from PySide6.QtCore import QObject, Signal, Slot

from .media import decode_test, probe, validate
from .models import Job

# HandBrake progress text differs slightly by version, so the expression is
# intentionally permissive around percentage, FPS, and ETA.
PROGRESS = re.compile(
    r"(?P<pct>\d+(?:\.\d+)?)\s*%.*?(?P<fps>\d+(?:\.\d+)?)\s*fps.*?ETA\s*(?P<eta>[\dhms:]+)",
    re.I,
)


class ConversionWorker(QObject):
    job_updated = Signal(object)
    job_finished = Signal(object)
    log = Signal(str)
    all_finished = Signal()

    def __init__(self, jobs: list[Job], settings: dict, presets: dict):
        super().__init__()
        self.jobs = jobs
        self.settings = settings
        self.presets = presets
        self.stop_requested = False
        self.process: subprocess.Popen[str] | None = None
        self.active_job: Job | None = None
        self.paused = False

    def command_for(self, job: Job) -> list[str]:
        """Build a vendor-aware HandBrakeCLI command for one job.

        NVENC accepts an explicit ``gpu=N`` encoder option. Intel QSV and AMD
        VCN device routing is handled by HandBrake and the installed driver;
        unsupported decoder flags are never added. CPU encoders receive no
        hardware-specific options.
        """
        preset = self.presets[job.preset]
        encoder = job.encoder_name or preset.get("encoder", "x265_10bit")
        command = [
            self.settings["handbrake_path"],
            "--input", job.source,
            "--output", job.output,
            "--encoder", encoder,
            "--quality", str(preset["quality"]),
            "--encoder-preset", preset["preset"],
            "--all-audio", "--aencoder", "copy",
            "--all-subtitles", "--markers", "--metadata-passthru",
        ]
        if job.encoder_vendor == "NVIDIA":
            command += ["--encopts", f"gpu={job.gpu_index}"]
        if job.hardware_decode in {"nvdec", "qsv"}:
            command += ["--enable-hw-decoding", job.hardware_decode]
        return command

    @Slot()
    def run(self) -> None:
        """Process queued jobs sequentially on the selected GPU."""
        for job in self.jobs:
            if self.stop_requested:
                break
            if job.status not in {"Queued", "Retry"}:
                continue
            self.active_job = job
            try:
                self._convert(job)
            except Exception as exc:
                job.status = "Failed"
                job.error = str(exc)
                self.job_finished.emit(job)
        self.active_job = None
        self.all_finished.emit()

    def _convert(self, job: Job) -> None:
        source = Path(job.source)
        output = Path(job.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        job.source_size = source.stat().st_size
        job.source_info = probe(job.source, self.settings["ffprobe_path"]).__dict__
        job.status = "Converting"
        self.job_updated.emit(job)

        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        self.process = subprocess.Popen(
            self.command_for(job),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            creationflags=flags,
        )
        assert self.process.stdout is not None
        for line in self.process.stdout:
            self.log.emit(line.rstrip())
            match = PROGRESS.search(line)
            if match:
                job.progress = float(match.group("pct"))
                job.fps = float(match.group("fps"))
                job.eta = match.group("eta")
                self.job_updated.emit(job)

        return_code = self.process.wait()
        self.process = None
        if job.cancelled or self.stop_requested:
            job.status = "Cancelled"
            output.unlink(missing_ok=True)
            self.job_finished.emit(job)
            return
        if return_code != 0 or not output.exists() or output.stat().st_size == 0:
            raise RuntimeError(f"HandBrake failed with exit code {return_code}")

        # A completed process is not considered successful until validation.
        job.status = "Validating"
        self.job_updated.emit(job)
        output_info = probe(job.output, self.settings["ffprobe_path"])
        job.output_info = output_info.__dict__
        source_info = type("Media", (), job.source_info)()
        validation = validate(source_info, output_info, self.settings)
        if self.settings.get("decode_test", True):
            decode_ok, decode_message = decode_test(job.output, self.settings["ffmpeg_path"])
            validation["decode_test"] = decode_ok
            validation["decode_message"] = decode_message
            validation["passed"] = bool(validation["passed"] and decode_ok)
        job.validation = validation
        job.output_size = output.stat().st_size
        job.saved_bytes = job.source_size - job.output_size
        job.progress = 100.0
        job.replace_ready = bool(validation["passed"])
        job.status = "Validated" if job.replace_ready else "Validation Failed"
        self.job_finished.emit(job)

    def pause_active(self) -> None:
        """Suspend the active HandBrake process without losing progress."""
        if self.process and self.process.poll() is None and not self.paused:
            psutil.Process(self.process.pid).suspend()
            self.paused = True
            if self.active_job:
                self.active_job.status = "Paused"
                self.job_updated.emit(self.active_job)

    def resume_active(self) -> None:
        """Resume a previously suspended HandBrake process."""
        if self.process and self.process.poll() is None and self.paused:
            psutil.Process(self.process.pid).resume()
            self.paused = False
            if self.active_job:
                self.active_job.status = "Converting"
                self.job_updated.emit(self.active_job)

    def cancel_active(self) -> None:
        """Stop only the currently active conversion and remove partial output."""
        if self.active_job:
            self.active_job.cancelled = True
        if self.process and self.process.poll() is None:
            try:
                psutil.Process(self.process.pid).kill()
            except Exception:
                self.process.terminate()

    def stop_all(self) -> None:
        """Stop the queue after cancelling the active job."""
        self.stop_requested = True
        self.cancel_active()
