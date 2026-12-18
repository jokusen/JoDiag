param([string]$PythonVersion = "3")
# Local, non-admin install. Does not connect to a vehicle or change system policy.
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$venv = Join-Path (Get-Location) '.venv'
$python = Join-Path $venv 'Scripts/python.exe'
if (-not (Test-Path $python)) {
    & py "-$PythonVersion" -c "import sys; assert sys.version_info >= (3,11), 'Python 3.11+ required'"
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.11+ with launcher required' }
    & py "-$PythonVersion" -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw 'venv failed' }
}
& $python -c "import sys; assert sys.version_info >= (3,11)"
if ($LASTEXITCODE -ne 0) { throw "Python 3.11+ required" }
& $python -m pip install -r requirements-live.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
& $python -m unittest discover -s tests -q
if ($LASTEXITCODE -ne 0) { throw 'Tests failed' }
& $python -c "import tkinter, serial; r=tkinter.Tk(); r.destroy()"
if ($LASTEXITCODE -ne 0) { throw 'GUI or serial dependency unavailable' }
Write-Host 'JoDiag ready for offline use. Run .\scripts\start-windows.ps1'
