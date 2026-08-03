GPU Video Converter for Linux
=============================

Quick start
-----------
1. Open a terminal in this folder.
2. Run: chmod +x *.sh
3. Run: ./start_video_converter.sh

The first launch detects your Linux distribution and installs the required
system programs, creates a private Python environment, installs PySide6 and
psutil, verifies HandBrakeCLI/FFmpeg, checks GPU support, and adds the app to
your desktop application menu. Package installation may request your sudo
password. Later launches start immediately.

Supported automatic package managers
------------------------------------
- apt-get (Ubuntu, Debian, Linux Mint, Pop!_OS and derivatives)
- dnf (Fedora and compatible distributions)
- pacman (Arch Linux, Manjaro and derivatives)
- zypper (openSUSE and SUSE derivatives)

Documentation
-------------
LINUX_USER_GUIDE.md       Installation, usage, GPU setup, and troubleshooting
CODE_DOCUMENTATION.md     Developer architecture and code reference
doctor_linux.sh           Read-only dependency and GPU diagnostics

Useful commands
---------------
./setup_linux.sh             Install or verify all required software
./setup_linux.sh --repair    Rebuild the private Python environment
./doctor_linux.sh            Diagnose missing tools and hardware acceleration
./install_desktop_entry.sh   Add the app to the desktop application menu
./uninstall_desktop_entry.sh Remove only the application-menu shortcut

Core capabilities
-----------------
- NVIDIA NVENC, Intel Quick Sync, AMD VCN/VCE, and CPU encoding when reported
  by the installed Linux HandBrake build and graphics drivers
- Auto Encoder recommendations
- Files, folders, drag-and-drop, and text batch lists
- Per-job progress, FPS, ETA, pause, resume, cancel, and retry
- Output collision controls and optional folder mirroring
- ffprobe property validation and optional full FFmpeg decode test
- Safe replacement of validated originals with backups and rollback
- Saved queues, presets, history, and unfinished-queue recovery

Important safety rule
---------------------
Do not use Replace All until you have reviewed the validation results and backup
location. Keep independent backups of irreplaceable media.
