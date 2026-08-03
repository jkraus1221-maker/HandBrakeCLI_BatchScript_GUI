# GPU Video Converter — Code Documentation

## Architecture overview

The application is intentionally split into small modules. `main.py` starts the Qt event loop; `app/gui.py` coordinates user actions; `app/worker.py` runs HandBrake in a background thread; the remaining modules handle one focused responsibility each.

## Runtime flow

1. `main.py` calls `run_application()`.
2. `MainWindow` loads settings, presets, conversion history, and any unfinished autosaved queue.
3. `hardware.discover_targets()` asks HandBrake which encoders are available and combines that with Linux PCI display-adapter discovery.
4. The user adds videos, chooses output rules, a preset, and an encoder/device.
5. `resolve_outputs()` creates an absolute output path for every job.
6. `ConversionWorker` builds and runs one HandBrake command at a time.
7. `media.probe()` reads source/output properties using ffprobe.
8. `media.validate()` compares duration, resolution, frame rate, aspect ratio, tracks, chapters, and HDR state.
9. Optional `decode_test()` decodes the entire output with FFmpeg to detect corruption.
10. Completed jobs are written to SQLite by `HistoryDatabase`.
11. `safe_replace()` can replace originals only for validated jobs, with rollback protection and optional retained backups.

## Files and modules

### `main.py`
Small application entry point. It imports `run_application` and returns the Qt event-loop result.

### `app/models.py`
Defines shared dataclasses:

- `MediaInfo`: normalized ffprobe properties.
- `Job`: one conversion request, its UI state, encoder assignment, measurements, validation results, and replacement eligibility.

`Job.to_dict()` and `Job.from_dict()` support queue save/recovery.

### `app/settings.py`
Owns per-user configuration paths, default settings, built-in presets, JSON loading, and atomic JSON saving. Installer-discovered executable paths are merged before user overrides.

Important persisted files:

- `settings.json`: user choices.
- `tool_paths.json`: exact HandBrake/FFmpeg locations found by setup.
- `autosave_queue.json`: unfinished queue recovery.
- `presets/*.json`: editable preset definitions.

### `app/hardware.py`
Vendor-neutral encoder discovery.

- `handbrake_encoders()` parses `HandBrakeCLI --help`.
- `_linux_adapters()` reads display adapters through `lspci` when available.
- `discover_targets()` creates selectable NVIDIA, Intel, AMD, and CPU encoder targets.
- `recommend_target()` scores available targets for Balanced, Fastest, Best Compression, Highest Quality, or Lowest Power.

The program only displays encoders reported by the installed HandBrake build.

### `app/gpu.py`
NVIDIA-specific discovery and monitoring through `nvidia-smi`.

- `list_gpus()` returns index, UUID, name, VRAM, and driver version.
- `read_gpu()` returns live GPU/NVENC/NVDEC utilization, VRAM, temperature, power, clock, and fan data.

Intel and AMD conversion still works when equivalent monitoring counters are unavailable; the GUI shows N/A.

### `app/media.py`
Media inspection and safety checks.

- `probe()` runs ffprobe and normalizes metadata.
- `decode_test()` fully decodes a file with FFmpeg without writing output.
- `validate()` compares properties expected to survive conversion.
- `safe_replace()` first moves the original to a backup, then moves the validated output into its place. If the second move fails, it restores the original.

Codec and bitrate are intentionally not equality checks because changing them is the purpose of transcoding.

### `app/database.py`
SQLite conversion history. The database is created automatically and receives lightweight schema upgrades when columns are added in newer releases.

- `record()` stores final job results.
- `recent()` returns newest records.
- `search()` filters by source or output path.

### `app/worker.py`
Background conversion engine.

- `command_for()` builds a vendor-aware HandBrakeCLI command.
- `run()` processes eligible jobs sequentially.
- `_convert()` probes, converts, parses progress, validates, optionally decode-tests, and updates job state.
- `pause_active()`, `resume_active()`, and `cancel_active()` control the active process through `psutil`.
- `stop_all()` cancels the active job and prevents additional jobs from starting.

Qt signals are used so the worker never edits GUI widgets from the background thread.

### `app/gui.py`
Main PySide6 interface and workflow coordinator.

Major responsibilities:

- Build toolbar, queue, dashboard, details, history, and log tabs.
- Accept files/folders by dialog or drag-and-drop.
- Parse text batch lists.
- Deduplicate queue entries.
- Calculate output paths and collision behavior.
- Save/load/autosave queues.
- Assign explicit or automatic encoders.
- Start and control the worker thread.
- Refresh queue, summary, GPU metrics, and history.
- Confirm and perform validated replacement.

## Job status lifecycle

Typical successful lifecycle:

`Queued → Converting → Validating → Validated → Replaced`

Other states include `Paused`, `Cancelled`, `Failed`, `Validation Failed`, and `Retry`.

Only a job with `replace_ready = True` and status `Validated` can be replaced.

## Output naming and replacement

During conversion, the output uses the original stem and the selected container extension. The replacement stage moves the validated output to the exact original path, including the original filename and extension, so media-library references remain unchanged.

Because a file's extension may no longer describe its internal container after replacement, MKV output is recommended when replacing an original `.mkv`. Review container choices carefully before destructive replacement.

## Adding a new encoder

1. Add its HandBrake encoder identifier to `handbrake_encoders()`.
2. Add an `EncoderTarget` in `discover_targets()`.
3. Add vendor-specific command options in `ConversionWorker.command_for()` only when required.
4. Update recommendation scores if Auto Encoder should select it.
5. Add tests for discovery and command construction.

## Adding a validation check

1. Add the property to `MediaInfo`.
2. Extract it in `probe()`.
3. Add a Boolean result in `validate()`.
4. The overall `passed` value will include it when added before the final `all()` call.
5. Update the user guide so users understand why a job may fail validation.

## Data safety notes

- Output paths are absolute before conversion begins.
- Partial outputs are deleted after cancellation.
- Replacement is blocked until validation passes.
- Replacement uses a backup-first transaction with rollback.
- JSON settings/queues are saved atomically with a temporary file.
- The SQLite history database is separate from the queue and settings.

## Development and testing

From the project folder:

```bash
python -m compileall .
python main.py
```

Recommended manual tests:

- Add files, a folder, and a text list.
- Test every collision mode.
- Test mirrored and flat output layouts.
- Test Auto Encoder and each installed vendor encoder.
- Pause/resume/cancel an active job.
- Force a validation failure with a deliberately shortened output.
- Confirm replacement rollback by making the target directory temporarily unwritable.
- Close during an unfinished queue and verify recovery on relaunch.

## Linux setup and desktop files

- `setup_linux.sh`: detects apt-get, dnf, pacman, or zypper; installs system
  dependencies; creates the private virtual environment; writes
  `tool_paths.json`; and runs readiness checks.
- `start_video_converter.sh`: performs first-run setup when required and launches
  the application with the private Python interpreter.
- `doctor_linux.sh`: performs read-only dependency, Python, PCI, NVIDIA, and
  VA-API diagnostics.
- `install_desktop_entry.sh`: installs a per-user freedesktop application entry
  and scalable SVG icon without copying or modifying the project source.
- `uninstall_desktop_entry.sh`: removes only that per-user desktop integration.
