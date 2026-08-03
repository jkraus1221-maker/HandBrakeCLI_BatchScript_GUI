"""Main PySide6 desktop interface for the video conversion application.

This file is intentionally well commented because it is the best starting point
for anyone who wants to change the user interface. Conversion, probing, GPU
monitoring, settings, and database code live in separate modules so each part can
be maintained without turning the program into one oversized script.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import sys
from typing import Iterable

from PySide6.QtCore import QThread, QTimer, Qt
from PySide6.QtGui import QAction, QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QAbstractItemView, QCheckBox, QComboBox, QFileDialog,
    QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMainWindow, QMessageBox, QProgressBar, QPushButton, QSpinBox,
    QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QTextEdit,
    QToolBar, QVBoxLayout, QWidget,
)
from PySide6.QtCore import QUrl

from .database import HistoryDatabase
from .gpu import read_gpu
from .hardware import discover_targets, recommend_target
from .media import safe_replace
from .models import Job
from .settings import (
    APP_DIR, AUTOSAVE_QUEUE, CONFIG_DIR, load_json, load_presets, load_settings,
    save_json, save_settings,
)
from .worker import ConversionWorker

VIDEO_EXTENSIONS = {
    ".mkv", ".mp4", ".m4v", ".avi", ".mov", ".wmv", ".ts", ".mts",
    ".m2ts", ".webm", ".mpg", ".mpeg", ".vob",
}
QUEUE_COLUMNS = [
    "File", "Status", "Progress", "FPS", "ETA", "GPU", "Output", "Saved",
]


def format_bytes(value: int) -> str:
    """Convert a byte count into a compact human-readable value."""
    number = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(number) < 1024 or unit == "TB":
            return f"{number:.1f} {unit}"
        number /= 1024
    return f"{number:.1f} TB"


class DropTable(QTableWidget):
    """Queue table that accepts video files and folders from Linux file managers."""

    def __init__(self, owner: "MainWindow"):
        super().__init__(0, len(QUEUE_COLUMNS))
        self.owner = owner
        self.setHorizontalHeaderLabels(QUEUE_COLUMNS)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setAcceptDrops(True)
        self.setAlternatingRowColors(True)
        self.verticalHeader().setVisible(False)
        header = self.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(6, QHeaderView.Stretch)

    def dragEnterEvent(self, event):  # noqa: N802 - Qt naming convention
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event):  # noqa: N802 - Qt naming convention
        if event.mimeData().hasUrls():
            paths = [Path(url.toLocalFile()) for url in event.mimeData().urls()]
            self.owner.add_paths(paths)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)


class MainWindow(QMainWindow):
    """Top-level application window and queue coordinator."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("GPU Video Converter")
        self.resize(1400, 850)

        self.settings = load_settings()
        self.presets = load_presets()
        self.jobs: list[Job] = []
        self.encoder_targets = []
        self.thread: QThread | None = None
        self.worker: ConversionWorker | None = None
        self.database = HistoryDatabase(CONFIG_DIR / "history.sqlite3")

        self._build_interface()
        self._load_encoders()
        self._restore_unfinished_queue()

        # GPU statistics are lightweight and update once per second.
        self.gpu_timer = QTimer(self)
        self.gpu_timer.timeout.connect(self.update_gpu_dashboard)
        self.gpu_timer.start(1000)

    # ------------------------------------------------------------------ UI --
    def _build_interface(self) -> None:
        """Create the toolbar, queue, detail panels, and status dashboard."""
        toolbar = QToolBar("Main controls")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)
        actions = [
            ("Add Files", self.choose_files),
            ("Add Folder", self.choose_folder),
            ("Add Text List", self.choose_text_list),
            ("Save Queue", self.save_queue_as),
            ("Load Queue", self.load_queue_from_file),
            ("Remove Selected", self.remove_selected),
            ("Clear Finished", self.clear_finished),
        ]
        for text, callback in actions:
            action = QAction(text, self)
            action.triggered.connect(callback)
            toolbar.addAction(action)

        central = QWidget()
        root = QVBoxLayout(central)

        # Conversion setup stays above the queue so important controls remain
        # visible even on smaller displays or high desktop scaling settings.
        setup_box = QGroupBox("Conversion setup")
        setup = QGridLayout(setup_box)
        self.output_edit = QLineEdit(self.settings.get("output_folder", ""))
        output_button = QPushButton("Browse…")
        output_button.clicked.connect(self.choose_output_folder)
        self.preset_combo = QComboBox()
        self.preset_combo.addItems(self.presets.keys())
        self.preset_combo.setCurrentText(self.settings.get("last_preset", "Movies"))
        self.preset_combo.currentTextChanged.connect(self.apply_preset_to_selected)
        self.gpu_combo = QComboBox()
        self.gpu_combo.currentIndexChanged.connect(self.gpu_changed)
        refresh_gpu = QPushButton("Refresh Encoders")
        refresh_gpu.clicked.connect(self._load_encoders)
        self.auto_goal_combo = QComboBox()
        self.auto_goal_combo.addItems(["Balanced", "Fastest", "Best Compression", "Highest Quality", "Lowest Power"])
        self.auto_goal_combo.setCurrentText(self.settings.get("auto_encoder_goal", "Balanced"))
        self.auto_goal_combo.currentTextChanged.connect(self.auto_goal_changed)
        self.collision_combo = QComboBox()
        self.collision_combo.addItems(["Skip", "Overwrite", "Rename"])
        self.collision_combo.setCurrentText(self.settings.get("collision_mode", "Rename"))
        self.mirror_check = QCheckBox("Mirror source folder structure")
        self.mirror_check.setChecked(bool(self.settings.get("mirror_folders", False)))
        self.decode_check = QCheckBox("Full FFmpeg decode test after conversion")
        self.decode_check.setChecked(bool(self.settings.get("decode_test", True)))

        setup.addWidget(QLabel("Output folder"), 0, 0)
        setup.addWidget(self.output_edit, 0, 1, 1, 4)
        setup.addWidget(output_button, 0, 5)
        setup.addWidget(QLabel("Preset"), 1, 0)
        setup.addWidget(self.preset_combo, 1, 1)
        setup.addWidget(QLabel("Encoder / device"), 1, 2)
        setup.addWidget(self.gpu_combo, 1, 3)
        setup.addWidget(refresh_gpu, 1, 4)
        setup.addWidget(QLabel("Auto priority"), 1, 5)
        setup.addWidget(self.auto_goal_combo, 1, 6)
        setup.addWidget(QLabel("Existing output"), 2, 0)
        setup.addWidget(self.collision_combo, 2, 1)
        setup.addWidget(self.mirror_check, 2, 2, 1, 2)
        setup.addWidget(self.decode_check, 2, 4, 1, 2)
        root.addWidget(setup_box)

        button_row = QHBoxLayout()
        self.start_button = QPushButton("START CONVERSIONS")
        self.start_button.setMinimumHeight(46)
        self.start_button.clicked.connect(self.start_conversions)
        self.pause_button = QPushButton("Pause Active")
        self.pause_button.clicked.connect(lambda: self.worker and self.worker.pause_active())
        self.resume_button = QPushButton("Resume Active")
        self.resume_button.clicked.connect(lambda: self.worker and self.worker.resume_active())
        self.cancel_button = QPushButton("Cancel Active")
        self.cancel_button.clicked.connect(lambda: self.worker and self.worker.cancel_active())
        self.stop_button = QPushButton("Stop Queue")
        self.stop_button.clicked.connect(lambda: self.worker and self.worker.stop_all())
        self.replace_button = QPushButton("REPLACE ALL VALIDATED ORIGINALS")
        self.replace_button.clicked.connect(self.replace_all)
        self.replace_button.setEnabled(False)
        for button in (
            self.start_button, self.pause_button, self.resume_button,
            self.cancel_button, self.stop_button, self.replace_button,
        ):
            button_row.addWidget(button)
        root.addLayout(button_row)

        splitter = QSplitter(Qt.Vertical)
        self.queue_table = DropTable(self)
        self.queue_table.itemSelectionChanged.connect(self.show_selected_details)
        splitter.addWidget(self.queue_table)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_details_tab(), "Selected File")
        self.tabs.addTab(self._build_dashboard_tab(), "Dashboard")
        self.tabs.addTab(self._build_history_tab(), "History")
        self.tabs.addTab(self._build_log_tab(), "Activity Log")
        splitter.addWidget(self.tabs)
        splitter.setSizes([520, 280])
        root.addWidget(splitter)
        self.setCentralWidget(central)
        self.statusBar().showMessage("Ready — add files, a folder, or a text list")

    def _build_details_tab(self) -> QWidget:
        """Build the selected-job inspector and queue-editing controls."""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        self.details_text = QTextEdit()
        self.details_text.setReadOnly(True)
        layout.addWidget(self.details_text)
        controls = QHBoxLayout()
        for text, callback in (
            ("Move Up", lambda: self.move_selected(-1)),
            ("Move Down", lambda: self.move_selected(1)),
            ("Retry", self.retry_selected),
            ("Open Source Folder", self.open_source_folder),
            ("Open Output Folder", self.open_output_folder),
        ):
            button = QPushButton(text)
            button.clicked.connect(callback)
            controls.addWidget(button)
        layout.addLayout(controls)
        return widget

    def _build_dashboard_tab(self) -> QWidget:
        """Build summary counters and live hardware-monitoring fields."""
        widget = QWidget()
        layout = QGridLayout(widget)
        self.summary_labels: dict[str, QLabel] = {}
        labels = [
            "Jobs", "Queued", "Running", "Validated", "Failed", "Space Saved",
            "GPU Load", "NVENC", "NVDEC", "VRAM", "Temperature", "Power",
        ]
        for index, name in enumerate(labels):
            box = QGroupBox(name)
            box_layout = QVBoxLayout(box)
            value = QLabel("—")
            value.setAlignment(Qt.AlignCenter)
            box_layout.addWidget(value)
            self.summary_labels[name] = value
            layout.addWidget(box, index // 6, index % 6)
        return widget

    def _build_history_tab(self) -> QWidget:
        """Build the searchable SQLite conversion-history view."""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        search_row = QHBoxLayout()
        self.history_search = QLineEdit()
        self.history_search.setPlaceholderText("Search source or output path")
        self.history_search.textChanged.connect(self.refresh_history)
        search_row.addWidget(self.history_search)
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.refresh_history)
        search_row.addWidget(refresh)
        layout.addLayout(search_row)
        self.history_table = QTableWidget(0, 8)
        self.history_table.setHorizontalHeaderLabels(
            ["Date", "Source", "Status", "Preset", "GPU", "Original", "Output", "Saved"]
        )
        self.history_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.history_table)
        self.refresh_history()
        return widget

    def _build_log_tab(self) -> QWidget:
        """Build the live HandBrake activity-log panel."""
        widget = QWidget()
        layout = QVBoxLayout(widget)
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        layout.addWidget(self.log_text)
        return widget

    # ------------------------------------------------------------- Discovery --
    def _load_encoders(self) -> None:
        """Probe HandBrake and populate Auto, NVIDIA, Intel, AMD, and CPU choices."""
        selected_id = self.settings.get("encoder_target_id", "auto")
        self.encoder_targets = discover_targets(self.settings["handbrake_path"])
        self.gpu_combo.blockSignals(True)
        self.gpu_combo.clear()
        self.gpu_combo.addItem("Auto — choose from available encoders", {"target_id": "auto"})
        selected_row = 0
        for row, target in enumerate(self.encoder_targets, start=1):
            self.gpu_combo.addItem(target.label, target.to_dict())
            if target.target_id == selected_id:
                selected_row = row
        self.gpu_combo.setCurrentIndex(selected_row)
        self.gpu_combo.blockSignals(False)
        self.gpu_changed()

    def _selected_target(self):
        """Return the explicit target or the recommendation for Auto mode."""
        data = self.gpu_combo.currentData() or {"target_id": "auto"}
        if data.get("target_id") == "auto":
            return recommend_target(self.encoder_targets, self.auto_goal_combo.currentText())
        return next((item for item in self.encoder_targets if item.target_id == data.get("target_id")), None)

    def auto_goal_changed(self, goal: str) -> None:
        """Save the Auto Encoder priority and reassign queued jobs."""
        self.settings["auto_encoder_goal"] = goal
        save_settings(self.settings)
        if (self.gpu_combo.currentData() or {}).get("target_id") == "auto":
            self.gpu_changed()

    def gpu_changed(self) -> None:
        """Persist and apply the selected vendor-neutral encoding target."""
        raw = self.gpu_combo.currentData() or {"target_id": "auto"}
        target = self._selected_target()
        self.settings["encoder_target_id"] = raw.get("target_id", "auto")
        self.settings["auto_encoder_goal"] = self.auto_goal_combo.currentText()
        if target:
            self.settings.update({
                "gpu_index": target.device_index,
                "gpu_name": target.device_name,
                "encoder_vendor": target.vendor,
                "encoder_name": target.encoder,
                "hardware_decode": target.decode_mode,
            })
        save_settings(self.settings)
        for job in self.jobs:
            if job.status in {"Queued", "Retry"} and target:
                job.gpu_index = target.device_index
                job.gpu_name = target.device_name
                job.encoder_target_id = target.target_id
                job.encoder_vendor = target.vendor
                job.encoder_name = target.encoder
                job.hardware_decode = target.decode_mode
        self.refresh_queue()
        if target:
            self.statusBar().showMessage(f"Selected: {target.label}")

    # --------------------------------------------------------------- Adding --
    def choose_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, "Add video files")
        self.add_paths(Path(path) for path in files)

    def choose_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Add a folder of videos")
        if folder:
            self.add_paths([Path(folder)])

    def choose_text_list(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Load video list", filter="Text files (*.txt);;All files (*)")
        if path:
            self.add_text_list(Path(path))

    def add_text_list(self, list_path: Path) -> None:
        """Load one video path per line from a plain-text batch list.

        Blank lines and comments beginning with ``#`` or ``;`` are ignored.
        Quotes, environment variables, and paths relative to the list file work.
        """
        paths: list[Path] = []
        missing: list[str] = []
        for raw in list_path.read_text(encoding="utf-8-sig").splitlines():
            line = raw.strip()
            if not line or line.startswith(("#", ";")):
                continue
            expanded = os.path.expandvars(line.strip('"\''))
            candidate = Path(expanded)
            if not candidate.is_absolute():
                candidate = list_path.parent / candidate
            if candidate.exists():
                paths.append(candidate)
            else:
                missing.append(str(candidate))
        self.add_paths(paths)
        if missing:
            QMessageBox.warning(self, "Missing files", f"{len(missing)} path(s) were not found. See Activity Log.")
            self.append_log("Missing paths:\n" + "\n".join(missing))

    def add_paths(self, paths: Iterable[Path]) -> None:
        """Normalize, deduplicate, and append files or recursively scanned folders."""
        existing = {str(Path(job.source).resolve()).lower() for job in self.jobs}
        added = 0
        for path in paths:
            candidates = path.rglob("*") if path.is_dir() else [path]
            for candidate in candidates:
                if not candidate.is_file() or candidate.suffix.lower() not in VIDEO_EXTENSIONS:
                    continue
                key = str(candidate.resolve()).lower()
                if key in existing:
                    continue
                target = self._selected_target()
                job = Job(
                    source=str(candidate.resolve()),
                    preset=self.preset_combo.currentText(),
                    gpu_index=target.device_index if target else "0",
                    gpu_name=target.device_name if target else "No encoder detected",
                    encoder_target_id=target.target_id if target else "",
                    encoder_vendor=target.vendor if target else "CPU",
                    encoder_name=target.encoder if target else "x265_10bit",
                    hardware_decode=target.decode_mode if target else "",
                )
                self.jobs.append(job)
                existing.add(key)
                added += 1
        self.resolve_outputs()
        self.refresh_queue()
        self.autosave_queue()
        self.statusBar().showMessage(f"Added {added} video(s)")

    # --------------------------------------------------------------- Output --
    def choose_output_folder(self) -> None:
        """Select and persist the destination root for converted files."""
        folder = QFileDialog.getExistingDirectory(self, "Select output folder", self.output_edit.text())
        if folder:
            self.output_edit.setText(folder)
            self.resolve_outputs()
            self.refresh_queue()

    def resolve_outputs(self) -> None:
        """Calculate and display full output paths before conversion starts."""
        output_root_text = self.output_edit.text().strip()
        if not output_root_text:
            for job in self.jobs:
                job.output = ""
            return
        output_root = Path(output_root_text).expanduser().resolve()
        sources = [Path(job.source) for job in self.jobs]
        common_root = Path(os.path.commonpath([str(path.parent) for path in sources])) if sources else None
        collision = self.collision_combo.currentText()
        for job in self.jobs:
            source = Path(job.source)
            container = self.presets.get(job.preset, {}).get("container", "mkv")
            destination_folder = output_root
            if self.mirror_check.isChecked() and common_root:
                try:
                    destination_folder /= source.parent.relative_to(common_root)
                except ValueError:
                    pass
            candidate = destination_folder / f"{source.stem}.{container}"
            if candidate.exists() and collision == "Rename":
                number = 1
                while candidate.exists():
                    candidate = destination_folder / f"{source.stem} ({number}).{container}"
                    number += 1
            job.output = str(candidate)

    def apply_preset_to_selected(self, name: str) -> None:
        rows = {index.row() for index in self.queue_table.selectedIndexes()}
        targets = rows or set(range(len(self.jobs)))
        for row in targets:
            if row < len(self.jobs) and self.jobs[row].status in {"Queued", "Retry"}:
                self.jobs[row].preset = name
        self.settings["last_preset"] = name
        self.resolve_outputs()
        self.refresh_queue()

    # ----------------------------------------------------------- Queue files --
    def save_queue_as(self) -> None:
        """Save the current queue as portable JSON."""
        path, _ = QFileDialog.getSaveFileName(self, "Save queue", filter="Video queue (*.json)")
        if path:
            if not path.lower().endswith(".json"):
                path += ".json"
            save_json(Path(path), [job.to_dict() for job in self.jobs])

    def load_queue_from_file(self) -> None:
        """Load jobs from a previously saved queue JSON file."""
        path, _ = QFileDialog.getOpenFileName(self, "Load queue", filter="Video queue (*.json)")
        if path:
            values = load_json(Path(path), [])
            self.jobs = [Job.from_dict(item) for item in values if isinstance(item, dict)]
            self.resolve_outputs()
            self.refresh_queue()

    def autosave_queue(self) -> None:
        """Persist queue state after meaningful changes for crash recovery."""
        save_json(AUTOSAVE_QUEUE, [job.to_dict() for job in self.jobs])

    def _restore_unfinished_queue(self) -> None:
        values = load_json(AUTOSAVE_QUEUE, [])
        unfinished = [Job.from_dict(item) for item in values if item.get("status") not in {"Validated", "Replaced"}]
        if unfinished and QMessageBox.question(self, "Restore queue", f"Restore {len(unfinished)} unfinished job(s)?") == QMessageBox.Yes:
            for job in unfinished:
                if job.status not in {"Queued", "Retry"}:
                    job.status = "Retry"
            self.jobs = unfinished
            self.resolve_outputs()
            self.refresh_queue()

    # ------------------------------------------------------------ Conversion --
    def start_conversions(self) -> None:
        if self.thread and self.thread.isRunning():
            QMessageBox.information(self, "Already running", "A conversion queue is already running.")
            return
        if not self.jobs:
            QMessageBox.warning(self, "Empty queue", "Add at least one video first.")
            return
        if not self.output_edit.text().strip():
            QMessageBox.warning(self, "Output required", "Select an output folder before starting.")
            return
        self.resolve_outputs()
        self._save_runtime_settings()
        if not self._tools_available():
            return

        collision = self.collision_combo.currentText()
        runnable = 0
        for job in self.jobs:
            if job.status not in {"Queued", "Retry"}:
                continue
            output = Path(job.output)
            if output.exists() and collision == "Skip":
                job.status = "Skipped"
            else:
                if output.exists() and collision == "Overwrite":
                    output.unlink()
                runnable += 1
        if not runnable:
            self.refresh_queue()
            QMessageBox.information(self, "Nothing to run", "Every queued output already exists or is not runnable.")
            return

        # A QThread keeps HandBrake and validation work away from the GUI thread.
        self.thread = QThread(self)
        self.worker = ConversionWorker(self.jobs, self.settings.copy(), self.presets)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.job_updated.connect(self.on_job_updated)
        self.worker.job_finished.connect(self.on_job_finished)
        self.worker.log.connect(self.append_log)
        self.worker.all_finished.connect(self.on_all_finished)
        self.worker.all_finished.connect(self.thread.quit)
        self.thread.finished.connect(self.thread.deleteLater)
        self.start_button.setEnabled(False)
        self.thread.start()
        self.statusBar().showMessage("Conversion queue running")

    def _save_runtime_settings(self) -> None:
        self.settings.update({
            "output_folder": self.output_edit.text().strip(),
            "collision_mode": self.collision_combo.currentText(),
            "mirror_folders": self.mirror_check.isChecked(),
            "decode_test": self.decode_check.isChecked(),
            "last_preset": self.preset_combo.currentText(),
            "auto_encoder_goal": self.auto_goal_combo.currentText(),
            "encoder_target_id": (self.gpu_combo.currentData() or {}).get("target_id", "auto"),
        })
        save_settings(self.settings)

    def _tools_available(self) -> bool:
        missing = []
        for key in ("handbrake_path", "ffmpeg_path", "ffprobe_path"):
            value = self.settings.get(key, "")
            if not (Path(value).exists() or shutil.which(value)):
                missing.append(value)
        if missing:
            QMessageBox.critical(
                self,
                "Required tools missing",
                "Install or place these tools beside the application:\n\n" + "\n".join(missing),
            )
            return False
        return True

    def on_job_updated(self, job: Job) -> None:
        self.refresh_queue()
        self.autosave_queue()

    def on_job_finished(self, job: Job) -> None:
        self.database.record(job)
        self.refresh_queue()
        self.refresh_history()
        self.autosave_queue()

    def on_all_finished(self) -> None:
        self.start_button.setEnabled(True)
        self.worker = None
        self.statusBar().showMessage("Queue finished")
        self.refresh_queue()

    # ------------------------------------------------------------ Replacing --
    def replace_all(self) -> None:
        """Replace only validated originals, retaining rollback backups."""
        eligible = [job for job in self.jobs if job.replace_ready and job.status == "Validated"]
        if not eligible:
            QMessageBox.information(self, "Nothing eligible", "No validated files are ready to replace originals.")
            return
        answer = QMessageBox.warning(
            self,
            "Replace originals",
            f"Replace {len(eligible)} original file(s)?\n\nBackups will be stored in:\n{self.settings['backup_folder']}",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        failures = []
        for job in eligible:
            try:
                safe_replace(
                    Path(job.source), Path(job.output),
                    Path(self.settings["backup_folder"]),
                    bool(self.settings.get("keep_backups", True)),
                )
                job.status = "Replaced"
                job.replace_ready = False
            except Exception as exc:
                failures.append(f"{job.name}: {exc}")
        self.refresh_queue()
        self.autosave_queue()
        if failures:
            QMessageBox.critical(self, "Some replacements failed", "\n".join(failures))
        else:
            QMessageBox.information(self, "Replacement complete", f"Replaced {len(eligible)} original file(s).")

    # --------------------------------------------------------------- Tables --
    def refresh_queue(self) -> None:
        """Redraw all queue rows and update replacement eligibility."""
        self.queue_table.setRowCount(len(self.jobs))
        for row, job in enumerate(self.jobs):
            values = [
                job.name, job.status, "", f"{job.fps:.1f}" if job.fps else "—",
                job.eta, f"{job.encoder_vendor}: {job.gpu_name} / {job.encoder_name}", job.output or "Select output folder",
                format_bytes(job.saved_bytes) if job.saved_bytes else "—",
            ]
            for column, value in enumerate(values):
                if column == 2:
                    progress = QProgressBar()
                    progress.setRange(0, 100)
                    progress.setValue(int(job.progress))
                    progress.setFormat(f"{job.progress:.1f}%")
                    self.queue_table.setCellWidget(row, column, progress)
                else:
                    item = QTableWidgetItem(str(value))
                    item.setFlags(item.flags() & ~Qt.ItemIsEditable)
                    item.setToolTip(str(value))
                    self.queue_table.setItem(row, column, item)
        self.update_summary()
        self.replace_button.setEnabled(any(job.replace_ready and job.status == "Validated" for job in self.jobs))

    def update_summary(self) -> None:
        """Recalculate queue counts and total storage savings."""
        counts = {name: 0 for name in ("Queued", "Running", "Validated", "Failed")}
        for job in self.jobs:
            if job.status in {"Queued", "Retry"}:
                counts["Queued"] += 1
            elif job.status in {"Converting", "Paused", "Validating"}:
                counts["Running"] += 1
            elif job.status in {"Validated", "Replaced"}:
                counts["Validated"] += 1
            elif job.status in {"Failed", "Validation Failed"}:
                counts["Failed"] += 1
        self.summary_labels["Jobs"].setText(str(len(self.jobs)))
        for key in counts:
            self.summary_labels[key].setText(str(counts[key]))
        self.summary_labels["Space Saved"].setText(format_bytes(sum(max(0, job.saved_bytes) for job in self.jobs)))

    def update_gpu_dashboard(self) -> None:
        """Refresh live NVIDIA metrics or show N/A for unavailable vendors."""
        target = self._selected_target()
        if not target or target.vendor != "NVIDIA":
            for key in ("GPU Load", "NVENC", "NVDEC", "VRAM", "Temperature", "Power"):
                self.summary_labels[key].setText("N/A" if target else "—")
            return
        stats = read_gpu(target.device_index)
        if not stats:
            for key in ("GPU Load", "NVENC", "NVDEC", "VRAM", "Temperature", "Power"):
                self.summary_labels[key].setText("—")
            return
        self.summary_labels["GPU Load"].setText(f"{stats['gpu']}%")
        self.summary_labels["NVENC"].setText(f"{stats['encoder']}%")
        self.summary_labels["NVDEC"].setText(f"{stats['decoder']}%")
        self.summary_labels["VRAM"].setText(f"{stats['memory_used']} / {stats['memory_total']} MiB")
        self.summary_labels["Temperature"].setText(f"{stats['temperature']} °C")
        self.summary_labels["Power"].setText(f"{stats['power']} W")

    def refresh_history(self) -> None:
        """Reload recent or filtered database records into the history table."""
        if not hasattr(self, "history_table"):
            return
        text = self.history_search.text().strip() if hasattr(self, "history_search") else ""
        rows = list(self.database.search(text)) if text else self.database.recent()
        self.history_table.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            values = [
                row["completed_at"], row["source"], row["status"], row["preset"],
                f"{row['gpu_index'] or ''}: {row['gpu_name'] or ''}",
                format_bytes(row["source_size"] or 0), format_bytes(row["output_size"] or 0),
                format_bytes(row["saved_bytes"] or 0),
            ]
            for column, value in enumerate(values):
                self.history_table.setItem(row_index, column, QTableWidgetItem(str(value)))

    # ------------------------------------------------------------ Selection --
    def selected_row(self) -> int | None:
        rows = sorted({index.row() for index in self.queue_table.selectedIndexes()})
        return rows[0] if rows else None

    def show_selected_details(self) -> None:
        """Display source, output, encoder, validation, and error details."""
        row = self.selected_row()
        if row is None or row >= len(self.jobs):
            self.details_text.clear()
            return
        job = self.jobs[row]
        details = {
            "source": job.source,
            "output": job.output,
            "status": job.status,
            "preset": job.preset,
            "gpu": f"{job.encoder_vendor}: {job.gpu_name} / {job.encoder_name}",
            "source_size": format_bytes(job.source_size),
            "output_size": format_bytes(job.output_size),
            "saved": format_bytes(job.saved_bytes),
            "source_media": job.source_info,
            "output_media": job.output_info,
            "validation": job.validation,
            "error": job.error,
        }
        self.details_text.setPlainText(json.dumps(details, indent=2))

    def remove_selected(self) -> None:
        """Remove selected non-running jobs from the queue."""
        rows = sorted({index.row() for index in self.queue_table.selectedIndexes()}, reverse=True)
        for row in rows:
            if self.jobs[row].status not in {"Converting", "Paused", "Validating"}:
                del self.jobs[row]
        self.refresh_queue()
        self.autosave_queue()

    def clear_finished(self) -> None:
        """Keep only queued, retrying, or active jobs."""
        active = {"Queued", "Retry", "Converting", "Paused", "Validating"}
        self.jobs = [job for job in self.jobs if job.status in active]
        self.refresh_queue()
        self.autosave_queue()

    def move_selected(self, offset: int) -> None:
        """Move the first selected job up or down by one queue position."""
        row = self.selected_row()
        if row is None:
            return
        destination = row + offset
        if 0 <= destination < len(self.jobs):
            self.jobs[row], self.jobs[destination] = self.jobs[destination], self.jobs[row]
            self.refresh_queue()
            self.queue_table.selectRow(destination)
            self.autosave_queue()

    def retry_selected(self) -> None:
        """Reset a selected failed or cancelled job for another attempt."""
        row = self.selected_row()
        if row is not None:
            job = self.jobs[row]
            job.status = "Retry"
            job.error = ""
            job.progress = 0
            job.cancelled = False
            job.replace_ready = False
            self.refresh_queue()

    def open_source_folder(self) -> None:
        row = self.selected_row()
        if row is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(self.jobs[row].source).parent)))

    def open_output_folder(self) -> None:
        row = self.selected_row()
        if row is not None and self.jobs[row].output:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(self.jobs[row].output).parent)))

    def append_log(self, text: str) -> None:
        """Append one HandBrake output line to the Activity Log tab."""
        self.log_text.append(text)

    def closeEvent(self, event):  # noqa: N802 - Qt naming convention
        self._save_runtime_settings()
        self.autosave_queue()
        if self.worker:
            self.worker.stop_all()
        event.accept()


def run_application() -> int:
    """Create the Qt application and enter its event loop."""
    application = QApplication(sys.argv)
    application.setApplicationName("GPU Video Converter")
    window = MainWindow()
    window.show()
    return application.exec()
