param(
    [switch]$NoClean
)

$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $RootDir

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    python -m venv .venv
}

$pythonExe = Join-Path $RootDir ".venv\Scripts\python.exe"

& $pythonExe -m pip install -r requirements.txt
& $pythonExe -m pip install pyinstaller

$pyinstallerArgs = @(
    "--noconfirm"
    "--windowed"
    "--onedir"
    "--name", "HometaxBulkMaker"
    "--collect-all", "streamlit"
    "--copy-metadata", "streamlit"
    "--copy-metadata", "altair"
    "--copy-metadata", "pandas"
    "--copy-metadata", "openpyxl"
    "--copy-metadata", "xlrd"
    "--copy-metadata", "xlwt"
    "--hidden-import", "xlrd"
    "--hidden-import", "xlwt"
    "--hidden-import", "pythoncom"
    "--hidden-import", "pywintypes"
    "--hidden-import", "win32com"
    "--hidden-import", "win32com.client"
    "--add-data", "app;app"
    "--add-data", "streamlit_app.py;."
    "--add-data", "resources;resources"
    "--add-data", "data/converted/.gitkeep;data/converted"
    "--add-data", "data/generated/.gitkeep;data/generated"
    "--add-data", "data/raw_upload/.gitkeep;data/raw_upload"
    "run_desktop.py"
)

if (-not $NoClean) {
    $pyinstallerArgs = @("--clean") + $pyinstallerArgs
}

& $pythonExe -m PyInstaller @pyinstallerArgs

$exeCandidates = Get-ChildItem -Path "dist" -Filter "HometaxBulkMaker.exe" -Recurse -ErrorAction SilentlyContinue
if (-not $exeCandidates -or $exeCandidates.Count -eq 0) {
    Write-Error "Build finished but no HometaxBulkMaker.exe was found under dist\ . Check PyInstaller output above."
    exit 1
}

$primaryExe = $exeCandidates[0].FullName
$bundleDir = Split-Path -Parent $primaryExe
$legacyFlatExe = Join-Path $RootDir "dist\HometaxBulkMaker.exe"
$legacyZipPath = Join-Path $RootDir "dist\HometaxBulkMaker-windows.zip"

if (Test-Path $legacyFlatExe) {
    Remove-Item $legacyFlatExe -Force
}

if (Test-Path $legacyZipPath) {
    Remove-Item $legacyZipPath -Force
}

Write-Host ""
Write-Host "Build complete."
Write-Host "Output:"
Write-Host (" - " + $primaryExe)
Write-Host (" - " + $bundleDir)
Write-Host ""
Write-Host "IMPORTANT:"
Write-Host " - Run dist\HometaxBulkMaker\HometaxBulkMaker.exe"
Write-Host " - Do not run a copied standalone exe without the _internal folder"
