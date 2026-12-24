<#
.SYNOPSIS
    Builds IoT Console for Windows: the app and an Inno Setup installer.

.DESCRIPTION
    Everything to keep goes into the "compiled" folder in the project root:
        compiled\IoTConsole\IoTConsole.exe         the app (keep the folder together)
        compiled\IoTConsole-Setup-<version>.exe    the installer

    The version comes from src\iot_console\__init__.py.
    To build by double-clicking, use build_windows.bat.

.PARAMETER Clean
    Recreate the build environment and discard cached build files first.

.PARAMETER SkipInstaller
    Build only the app, without the installer.
#>
param(
    [switch]$Clean,
    [switch]$SkipInstaller
)

$ErrorActionPreference = 'Stop'
$AppName = 'IoTConsole'
$Root = $PSScriptRoot
$Venv = Join-Path $Root '.venv-build'
$Work = Join-Path $Root 'build\windows'
$Output = Join-Path $Root 'compiled'
$VenvPython = Join-Path $Venv 'Scripts\python.exe'

function Write-Step([string]$Text) {
    Write-Host ''
    Write-Host "==> $Text" -ForegroundColor Cyan
}

function Invoke-Tool([string]$What, [string]$Exe, [string[]]$Arguments) {
    # pip and PyInstaller log to stderr, which must not count as a failure.
    $ErrorActionPreference = 'Continue'
    & $Exe @Arguments | Out-Host
    if ($LASTEXITCODE -ne 0) {
        throw "$What failed (exit code $LASTEXITCODE). See the messages above."
    }
}

function Test-Python([string]$Exe, [string[]]$Prefix) {
    $ErrorActionPreference = 'Continue'
    $check = 'import sys; sys.exit(0 if sys.version_info >= (3, 9) and sys.maxsize > 2**32 else 1)'
    try {
        & $Exe @Prefix -c $check 2>$null | Out-Null
    }
    catch {
        return $false
    }
    return $LASTEXITCODE -eq 0
}

function New-BuildEnvironment {
    $candidates = @(
        @{ Exe = 'py'; Prefix = @('-3.12') },
        @{ Exe = 'py'; Prefix = @('-3') },
        @{ Exe = 'python'; Prefix = @() }
    )
    foreach ($candidate in $candidates) {
        if (-not (Get-Command $candidate.Exe -ErrorAction SilentlyContinue)) {
            continue
        }
        if (Test-Python $candidate.Exe $candidate.Prefix) {
            Invoke-Tool 'Creating the build environment' $candidate.Exe ($candidate.Prefix + @('-m', 'venv', $Venv))
            return
        }
    }
    throw '64-bit Python 3.9 or newer was not found. Install it from https://www.python.org/downloads/'
}

function Find-InnoCompiler {
    $command = Get-Command 'ISCC.exe' -ErrorAction SilentlyContinue
    if ($command) {
        return $command.Source
    }
    foreach ($version in 7, 6) {
        foreach ($base in $env:ProgramFiles, ${env:ProgramFiles(x86)}, "$env:LOCALAPPDATA\Programs") {
            $path = Join-Path $base "Inno Setup $version\ISCC.exe"
            if (Test-Path $path) {
                return $path
            }
        }
    }
    throw 'Inno Setup 6.3 or newer was not found. Install it from https://jrsoftware.org/isdl.php, or use -SkipInstaller.'
}

function Get-AppVersion {
    $text = Get-Content (Join-Path $Root 'src\iot_console\__init__.py') -Raw
    if ($text -notmatch '__version__\s*=\s*"([^"]+)"') {
        throw 'Could not read __version__ from src\iot_console\__init__.py'
    }
    return $Matches[1]
}

try {
    $version = Get-AppVersion
    Write-Host "Building IoT Console $version"

    # Look for Inno Setup first, so a missing tool does not waste a full build.
    if (-not $SkipInstaller) {
        $inno = Find-InnoCompiler
    }

    $builtExe = Join-Path $Output "$AppName\$AppName.exe"
    if (Get-Process $AppName -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $builtExe }) {
        throw "IoT Console is running from the compiled folder. Close it and try again."
    }

    if ($Clean) {
        Write-Step 'Removing the old build environment and cache'
        foreach ($folder in $Venv, $Work) {
            if (Test-Path $folder) {
                Remove-Item $folder -Recurse -Force
            }
        }
    }

    Write-Step 'Preparing the build environment'
    if (-not (Test-Path $VenvPython)) {
        New-BuildEnvironment
    }
    $requirements = Join-Path $Root 'requirements-desktop.txt'
    Invoke-Tool 'Installing the requirements' $VenvPython @(
        '-m', 'pip', 'install', '--quiet', '--disable-pip-version-check', '-r', $requirements
    )

    Write-Step 'Building the app'
    Invoke-Tool 'Building the app' $VenvPython @(
        (Join-Path $Root 'packaging\build_desktop.py'),
        '--name', $AppName, '--qt', 'pyqt6', '--dist', $Output, '--work', $Work
    )

    if (-not $SkipInstaller) {
        Write-Step 'Building the installer'
        Invoke-Tool 'Building the installer' $inno @(
            '/Qp',
            "/DAppVersion=$version",
            "/DSourceDir=$(Join-Path $Output $AppName)",
            "/DOutputDir=$Output",
            (Join-Path $Root 'packaging\windows_installer.iss')
        )
    }

    Write-Host ''
    Write-Host 'Build finished.' -ForegroundColor Green
    Write-Host "  App:       $builtExe"
    if (-not $SkipInstaller) {
        Write-Host "  Installer: $(Join-Path $Output "$AppName-Setup-$version.exe")"
    }
}
catch {
    Write-Host ''
    Write-Host "BUILD FAILED: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
exit 0
