<#
GPU Video Converter dependency installer for Windows 10/11.

What this script does:
  1. Installs Python, HandBrake, and FFmpeg through winget when missing.
  2. Creates an isolated Python virtual environment for the app.
  3. Installs the Python packages listed in requirements.txt.
  4. Finds HandBrakeCLI.exe, ffmpeg.exe, and ffprobe.exe.
  5. Writes tool_paths.json so the app can use exact executable paths.
  6. Checks NVIDIA, Intel, and AMD display adapters and available HandBrake encoders.

Third-party programs are installed from their normal Windows Package Manager
sources. They are not embedded inside this project archive.
#>

[CmdletBinding()]
param(
    [switch]$Repair
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$LogPath = Join-Path $Root "setup.log"
$ToolConfigPath = Join-Path $Root "tool_paths.json"
$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"

Start-Transcript -Path $LogPath -Append | Out-Null

function Write-Step([string]$Message) {
    Write-Host "`n==> $Message" -ForegroundColor Cyan
}

function Find-CommandPath([string]$Name) {
    $command = Get-Command $Name -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    return $null
}

function Refresh-ProcessPath {
    $machine = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $user = [Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = "$machine;$user"
}

function Require-Winget {
    $winget = Find-CommandPath "winget.exe"
    if (-not $winget) {
        throw @"
Windows Package Manager (winget) was not found.
Install or update 'App Installer' from Microsoft Store, then run this setup again.
On managed computers, your administrator may need to enable winget.
"@
    }
    return $winget
}

function Install-WingetPackage {
    param(
        [Parameter(Mandatory=$true)][string]$Id,
        [Parameter(Mandatory=$true)][string]$DisplayName
    )

    Write-Step "Installing $DisplayName"
    & winget install --id $Id --exact --source winget `
        --accept-package-agreements --accept-source-agreements `
        --disable-interactivity
    if ($LASTEXITCODE -ne 0) {
        throw "winget could not install $DisplayName (package $Id, exit code $LASTEXITCODE)."
    }
    Refresh-ProcessPath
}

function Find-PythonLauncher {
    $py = Find-CommandPath "py.exe"
    if ($py) { return $py }

    $candidates = @(
        "$env:LOCALAPPDATA\Programs\Python\Python313\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
        "$env:ProgramFiles\Python313\python.exe",
        "$env:ProgramFiles\Python312\python.exe",
        "$env:ProgramFiles\Python311\python.exe"
    )
    foreach ($candidate in $candidates) {
        if (Test-Path $candidate) { return $candidate }
    }
    return $null
}

function Find-HandBrakeCli {
    $direct = Find-CommandPath "HandBrakeCLI.exe"
    if ($direct) { return $direct }

    $candidates = @(
        "$env:ProgramFiles\HandBrake\HandBrakeCLI.exe",
        "${env:ProgramFiles(x86)}\HandBrake\HandBrakeCLI.exe",
        (Join-Path $Root "HandBrakeCLI.exe")
    )
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path $candidate)) { return $candidate }
    }
    return $null
}


function Install-OfficialHandBrakeCli {
    Write-Step "Downloading the official HandBrakeCLI release"
    $toolsDir = Join-Path $Root "tools\handbrake"
    New-Item -ItemType Directory -Path $toolsDir -Force | Out-Null

    # Query the official HandBrake GitHub release and select the 64-bit Windows CLI ZIP.
    $headers = @{ "User-Agent" = "GPU-Video-Converter-Setup" }
    $release = Invoke-RestMethod `
        -Uri "https://api.github.com/repos/HandBrake/HandBrake/releases/latest" `
        -Headers $headers
    $asset = $release.assets | Where-Object {
        $_.name -match '^HandBrakeCLI-.*-win-x86_64\.zip$'
    } | Select-Object -First 1

    if (-not $asset) {
        throw "The official HandBrake release did not contain a 64-bit Windows CLI ZIP."
    }

    $zipPath = Join-Path $env:TEMP $asset.name
    Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $zipPath -UseBasicParsing
    Expand-Archive -Path $zipPath -DestinationPath $toolsDir -Force
    Remove-Item $zipPath -Force -ErrorAction SilentlyContinue

    $cli = Get-ChildItem $toolsDir -Filter "HandBrakeCLI.exe" -File -Recurse |
        Select-Object -First 1
    if (-not $cli) { throw "HandBrakeCLI.exe was not found after extracting the official release." }
    return $cli.FullName
}

function Find-FfmpegTool([string]$FileName) {
    $direct = Find-CommandPath $FileName
    if ($direct) { return $direct }

    $local = Join-Path $Root $FileName
    if (Test-Path $local) { return $local }

    # winget may place portable package links here.
    $links = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Links\$FileName"
    if (Test-Path $links) { return $links }

    # Last-resort search inside winget's package directory.
    $packagesRoot = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Packages"
    if (Test-Path $packagesRoot) {
        $match = Get-ChildItem $packagesRoot -Filter $FileName -File -Recurse -ErrorAction SilentlyContinue |
            Select-Object -First 1
        if ($match) { return $match.FullName }
    }
    return $null
}

try {
    Write-Host "GPU Video Converter automatic setup" -ForegroundColor Green
    Write-Host "Installation log: $LogPath"

    Require-Winget | Out-Null

    Write-Step "Checking Python"
    $python = Find-PythonLauncher
    if (-not $python) {
        Install-WingetPackage -Id "Python.Python.3.12" -DisplayName "Python 3.12"
        $python = Find-PythonLauncher
    }
    if (-not $python) { throw "Python was installed but could not be located. Restart Windows and rerun setup." }
    Write-Host "Python: $python" -ForegroundColor Green

    Write-Step "Checking HandBrakeCLI"
    $handbrake = Find-HandBrakeCli
    if (-not $handbrake) {
        # Install the normal HandBrake package first. Some releases include or expose
        # the CLI; when they do not, download the CLI from HandBrake's official repo.
        try {
            Install-WingetPackage -Id "HandBrake.HandBrake" -DisplayName "HandBrake"
            $handbrake = Find-HandBrakeCli
        } catch {
            Write-Warning "The HandBrake winget package could not be installed: $($_.Exception.Message)"
        }
    }
    if (-not $handbrake) {
        $handbrake = Install-OfficialHandBrakeCli
    }
    Write-Host "HandBrakeCLI: $handbrake" -ForegroundColor Green

    Write-Step "Checking FFmpeg and ffprobe"
    $ffmpeg = Find-FfmpegTool "ffmpeg.exe"
    $ffprobe = Find-FfmpegTool "ffprobe.exe"
    if (-not $ffmpeg -or -not $ffprobe) {
        Install-WingetPackage -Id "Gyan.FFmpeg" -DisplayName "FFmpeg"
        $ffmpeg = Find-FfmpegTool "ffmpeg.exe"
        $ffprobe = Find-FfmpegTool "ffprobe.exe"
    }
    if (-not $ffmpeg -or -not $ffprobe) {
        throw "FFmpeg installed, but ffmpeg.exe or ffprobe.exe could not be located. Restart Windows and rerun setup."
    }
    Write-Host "FFmpeg: $ffmpeg" -ForegroundColor Green
    Write-Host "ffprobe: $ffprobe" -ForegroundColor Green

    Write-Step "Creating the private Python environment"
    if ($Repair -and (Test-Path (Join-Path $Root ".venv"))) {
        Remove-Item (Join-Path $Root ".venv") -Recurse -Force
    }
    if (-not (Test-Path $VenvPython)) {
        if ([IO.Path]::GetFileName($python).ToLowerInvariant() -eq "py.exe") {
            & $python -3.12 -m venv (Join-Path $Root ".venv")
            if ($LASTEXITCODE -ne 0) { & $python -3 -m venv (Join-Path $Root ".venv") }
        } else {
            & $python -m venv (Join-Path $Root ".venv")
        }
    }
    if (-not (Test-Path $VenvPython)) { throw "The Python virtual environment could not be created." }

    Write-Step "Installing Python packages"
    & $VenvPython -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw "pip could not be upgraded." }
    & $VenvPython -m pip install -r (Join-Path $Root "requirements.txt")
    if ($LASTEXITCODE -ne 0) { throw "Python dependencies could not be installed." }

    Write-Step "Saving exact tool locations"
    $toolConfig = [ordered]@{
        handbrake_path = $handbrake
        ffmpeg_path = $ffmpeg
        ffprobe_path = $ffprobe
        installed_at = (Get-Date).ToString("o")
    }
    $toolConfig | ConvertTo-Json | Set-Content -Path $ToolConfigPath -Encoding UTF8
    Write-Host "Saved: $ToolConfigPath" -ForegroundColor Green

    Write-Step "Checking GPU and hardware-encoder support"
    $nvidiaSmi = Find-CommandPath "nvidia-smi.exe"
    if (-not $nvidiaSmi) {
        $known = "$env:ProgramFiles\NVIDIA Corporation\NVSMI\nvidia-smi.exe"
        if (Test-Path $known) { $nvidiaSmi = $known }
    }
    if ($nvidiaSmi) {
        & $nvidiaSmi --query-gpu=index,name,driver_version --format=csv,noheader
        if ($LASTEXITCODE -eq 0) {
            Write-Host "NVIDIA driver and GPU detection passed." -ForegroundColor Green
        } else {
            Write-Warning "nvidia-smi exists but could not query a GPU. Update the NVIDIA driver."
        }
    } else {
        Write-Warning @"
NVIDIA tools were not found. This is normal on Intel-, AMD-, or CPU-only systems. Hardware-specific display drivers are not silently installed; install the current driver from the GPU or computer manufacturer when a hardware encoder is missing.
"@
    }

    # List all Windows display adapters. Intel and AMD hardware encoders are
    # enabled by their normal graphics drivers; HandBrake decides availability.
    try {
        Get-CimInstance Win32_VideoController |
            Select-Object Name, DriverVersion |
            Format-Table -AutoSize
    } catch {
        Write-Warning "Windows display adapters could not be enumerated."
    }

    Write-Host "Available HandBrake encoders on this computer:" -ForegroundColor Cyan
    & $handbrake --help 2>&1 | Select-String -Pattern "nvenc_|qsv_|vce_|x264|x265|svt_av1"

    Write-Step "Running final readiness checks"
    & $VenvPython -c "import PySide6, psutil; print('Python packages: OK')"
    if ($LASTEXITCODE -ne 0) { throw "The Python package readiness check failed." }
    & $handbrake --version | Select-Object -First 2
    if ($LASTEXITCODE -ne 0) { throw "HandBrakeCLI readiness check failed." }
    & $ffprobe -version | Select-Object -First 1
    if ($LASTEXITCODE -ne 0) { throw "ffprobe readiness check failed." }

    Write-Host "`nAll automatically installable requirements are ready." -ForegroundColor Green
    Stop-Transcript | Out-Null
    exit 0
}
catch {
    Write-Host "`nSETUP ERROR: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "See $LogPath for details." -ForegroundColor Yellow
    try { Stop-Transcript | Out-Null } catch {}
    exit 1
}
