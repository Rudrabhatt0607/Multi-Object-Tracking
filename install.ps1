$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (!(Test-Path '.venv\Scripts\python.exe')) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Could not create Python virtual environment. Install Python 3.10-3.13 with venv support.' }
}
$projectPython = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
& $projectPython -m pip install --upgrade -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw 'Package install failed. Check internet access and retry.' }
New-Item -ItemType Directory -Force models | Out-Null
& $projectPython prepare_models.py
if ($LASTEXITCODE -ne 0) { throw 'Model download failed. Check internet access and retry.' }
& $projectPython -c "import cv2, torch, ultralytics, PIL; print('Camera backends:', cv2.videoio_registry.getBackends()); print('CPU inference dependencies ready')"
if ($LASTEXITCODE -ne 0) { throw 'Dependency verification failed.' }
Write-Host 'Installation complete. Double-click launch.bat.'
