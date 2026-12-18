$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$python = Join-Path (Get-Location) '.venv/Scripts/python.exe'
if (-not (Test-Path $python)) { throw 'Run install-windows.ps1 first' }
& $python -m jodiag.gui
if ($LASTEXITCODE -ne 0) { throw 'JoDiag exited with an error' }
