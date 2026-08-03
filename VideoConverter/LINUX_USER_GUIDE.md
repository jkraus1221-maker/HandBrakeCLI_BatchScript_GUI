# GPU Video Converter v10 — Linux User Guide

## Fastest installation

After cloning or downloading the repository, open a terminal in the
`VideoConverter` folder and run:

```bash
chmod +x *.sh
./start_video_converter.sh
```

The first launch runs `setup_linux.sh`. It can request your sudo password to
install distribution packages. It then creates `.venv`, installs the Python
packages there, records the exact HandBrakeCLI/FFmpeg paths, validates the
installation, and adds **GPU Video Converter** to the desktop application menu.
Later launches reuse the verified environment.

Automatic setup supports apt-get, dnf, pacman, and zypper. The application can
still be used on another distribution after manually installing Python 3 with
venv support, HandBrakeCLI, FFmpeg/ffprobe, and the Qt runtime libraries.

## What setup installs

- Python 3, pip, and virtual-environment support
- HandBrakeCLI
- FFmpeg and ffprobe
- PySide6 and psutil in an application-private virtual environment
- PCI and VA-API diagnostic utilities where the distribution provides them
- Desktop-entry utilities and common Qt/X11/Wayland runtime libraries

Graphics drivers are hardware- and distribution-specific, so setup diagnoses
them rather than replacing a working driver automatically. CPU encoders remain
usable if no hardware encoder is available.

## Adding videos

Use **Add Files**, **Add Folder**, drag files or directories into the queue, or
load a text list containing one path per line. Duplicate paths are ignored.
Choose an output folder, collision behavior, optional directory mirroring, and
a preset before starting the queue.

## Choosing an encoder

The encoder list is built from `HandBrakeCLI --help` on the current computer.
Unsupported encoders are not shown.

- **Auto** chooses an available target for Balanced, Fastest, Best Compression,
  Highest Quality, or Lowest Power.
- **NVIDIA** uses NVENC and can route a job to a specific GPU index.
- **Intel** uses Quick Sync when the installed HandBrake build and Intel media
  driver expose it.
- **AMD** uses VCN/VCE when the installed HandBrake build and AMD driver expose
  it. AMD hardware decoding is not enabled by the application.
- **CPU** uses x264, x265, or SVT-AV1 and requires no GPU driver.

## Driver checks

Run:

```bash
./doctor_linux.sh
```

For NVIDIA, `nvidia-smi` must detect the GPU. Install the proprietary driver
recommended by your distribution if it is missing. For Intel or AMD, `vainfo`
should initialize and the user needs access to `/dev/dri/render*`; many
distributions grant this through the `render` or `video` group. Log out and back
in after a group-membership change.

The final authority is the encoder list printed by `HandBrakeCLI --help`, since
Linux HandBrake packages can be built with different hardware features.

## Validation and safe replacement

After conversion, the application compares duration, resolution, frame rate,
aspect ratio, audio tracks, subtitle tracks, chapters, and HDR state. The
optional full FFmpeg decode test detects damaged output. Replacement is enabled
only after validation passes.

Safe replacement moves the original into the configured backup directory before
placing the converted file at the original path. If that second move fails, the
original is restored. Keep backups enabled until you have reviewed the result.

## Repair and troubleshooting

Rebuild only the private Python environment and recheck system packages with:

```bash
./setup_linux.sh --repair
```

Setup output is saved in `setup.log`. Common fixes:

- If HandBrakeCLI is unavailable on Fedora/RHEL, enable a trusted repository
  that packages HandBrakeCLI, then rerun setup.
- If the GUI reports an XCB library error, rerun setup so the distribution's Qt
  runtime packages are installed.
- If a Wayland session has display problems, try launching once with
  `QT_QPA_PLATFORM=xcb ./start_video_converter.sh`.
- If files on a mounted drive cannot be replaced, verify write permission and
  choose a backup folder on a filesystem with sufficient free space.

## Removing the desktop shortcut

Run `./uninstall_desktop_entry.sh`. This removes only the application-menu entry
and icon. It does not delete the source folder, settings, queues, history, or
backups.
