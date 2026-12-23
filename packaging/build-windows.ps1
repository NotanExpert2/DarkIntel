# Run inside a fresh x64 Python environment. Installation tests are opt-in.
param([switch]$TestInstall)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
Set-Location (Split-Path $PSScriptRoot -Parent)
$root = (Get-Location).Path
$version = python -c "from darkintel import VERSION; print(VERSION)"
if ($LASTEXITCODE -ne 0 -or $version -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid application version' }
$compiler = Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe'
if (!(Test-Path $compiler)) { $compiler = (Get-Command ISCC.exe).Source }
$stage = Join-Path ([IO.Path]::GetTempPath()) ("DarkIntel-" + [guid]::NewGuid())
$dist = Join-Path $root 'dist'
$app = Join-Path $stage 'bin\DarkIntel'
$base = Join-Path $dist "DarkIntel-$version-windows-x64"
New-Item -ItemType Directory -Path $stage, $dist -Force | Out-Null

function Start-CheckedProcess([string]$File, [string[]]$Arguments) {
    $child = Start-Process -FilePath $File -ArgumentList $Arguments -PassThru
    if (!$child.WaitForExit(120000)) {
        $child.Kill($true)
        throw "Package test timed out for $File"
    }
    if ($child.ExitCode -ne 0) { throw "$File failed with exit code $($child.ExitCode)" }
}

function Test-DesktopBundle([string]$Directory) {
    $gui = Join-Path $Directory 'DarkIntel.exe'
    $cli = Join-Path $Directory 'DarkIntelCLI.exe'
    foreach ($name in 'DarkIntel.exe','DarkIntelCLI.exe','_internal\INPUTS.md','_internal\examples\demo.json','NOTICE.txt') {
        if (!(Test-Path -LiteralPath (Join-Path $Directory $name))) { throw "Missing $name" }
    }
    $output = & $cli --version
    if ($LASTEXITCODE -ne 0 -or $output -ne "DarkIntel $version") { throw 'CLI version mismatch' }
    & $cli check (Join-Path $Directory '_internal\examples\demo.json')
    if ($LASTEXITCODE -ne 0) { throw 'CLI could not review the bundled example' }
    Start-CheckedProcess $gui @('--self-test')
    $env:QT_QPA_PLATFORM = 'windows'
    try { Start-CheckedProcess $gui @('--window-test') }
    finally { Remove-Item Env:QT_QPA_PLATFORM -ErrorAction SilentlyContinue }
    Write-Host "Desktop and CLI tests passed for $Directory"
}

try {
    python -m PyInstaller --noconfirm --clean --log-level WARN --distpath "$stage\bin" --workpath "$stage\work" packaging/windows.spec
    if ($LASTEXITCODE -ne 0) { throw 'Bundling failed' }
    $icon = Get-ChildItem "$stage\work" -Filter DarkIntel.ico -Recurse | Select-Object -First 1
    Copy-Item packaging/NOTICE.txt $app
    New-Item -ItemType Directory "$app\licenses" | Out-Null
    Copy-Item packaging/GPL-3.txt, packaging/LGPL-3.txt "$app\licenses"
    $pythonLicense = python -c "import sys;from pathlib import Path;print(Path(sys.base_prefix)/'LICENSE.txt')"
    Copy-Item $pythonLicense "$app\licenses\Python.txt"
    $licenses = @'
import importlib.metadata as md
import pathlib, shutil, sys
for package in ("tzdata", "pyinstaller", "PySide6-Essentials", "shiboken6", "pypdf"):
    dist = md.distribution(package)
    for entry in dist.files or []:
        if entry.name.lower().startswith(("license", "copying", "notice")) and dist.locate_file(entry).is_file():
            shutil.copyfile(dist.locate_file(entry), pathlib.Path(sys.argv[1]) / (package + "-" + entry.name))
'@
    python -c $licenses "$app\licenses"
    if ($LASTEXITCODE -ne 0) { throw 'Failed to collect license notices' }
    & $compiler /Qp "/DAppVersion=$version" "/DAppSource=$app" "/DAppIcon=$($icon.FullName)" "/DOutputRoot=$dist" packaging/windows.iss
    if ($LASTEXITCODE -ne 0) { throw 'Installer compilation failed' }

    # Package only the frozen app, never the working directory or a user profile.
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $portable = "$base-portable.zip"
    if (Test-Path $portable) { throw 'Move the existing portable ZIP before rebuilding.' }
    [IO.Compression.ZipFile]::CreateFromDirectory($app, $portable, [IO.Compression.CompressionLevel]::Fastest, $true)
    [IO.Compression.ZipFile]::ExtractToDirectory($portable, "$stage\Portable test")
    Test-DesktopBundle "$stage\Portable test\DarkIntel"
    if ($TestInstall) {
        if ($env:GITHUB_ACTIONS -ne 'true') { throw 'Run installation tests only on a clean GitHub runner.' }
        $installed = Join-Path $env:LOCALAPPDATA 'Programs\DarkIntel'
        if (Test-Path $installed) { throw 'Refusing to overwrite an existing installation.' }
        Start-CheckedProcess "$base-setup.exe" @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/SP-')
        $shortcut = Join-Path ([Environment]::GetFolderPath('Programs')) 'DarkIntel.lnk'
        if (!(Test-Path $shortcut)) { throw 'Missing Start menu shortcut' }
        Test-DesktopBundle $installed
        Start-CheckedProcess "$installed\unins000.exe" @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART')
        if ((Test-Path "$installed\DarkIntel.exe") -or (Test-Path $shortcut)) { throw 'Uninstall check failed' }
        Write-Host 'Start menu and uninstallation tests passed.'
    }
} finally {
    Remove-Item -Recurse -Force $stage -ErrorAction SilentlyContinue
}
