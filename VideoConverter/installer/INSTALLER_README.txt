GPU VIDEO CONVERTER - WINDOWS INSTALLER PROJECT

To build the polished setup executable on a Windows 10 or Windows 11 computer:

1. Open the VideoConverter\installer folder.
2. Double-click Build_Windows_Installer.bat.
3. The builder installs Inno Setup with winget when needed.
4. The finished file appears in installer\Output as:
   GPU_Video_Converter_Setup_v10.exe

The resulting setup wizard provides:
- Per-user installation without requiring administrator access
- Modern Windows setup interface
- Start Menu shortcuts
- Optional desktop shortcut
- User guide shortcut
- Repair-components shortcut
- Apps & Features registration and uninstaller
- Upgrade support that preserves application-created files
- Optional first-run dependency installation

Why the installer is built on Windows:
Inno Setup's compiler is a Windows program. The project contains everything
needed to produce the EXE, but the final compilation must run on Windows.
