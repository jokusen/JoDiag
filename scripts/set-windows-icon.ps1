# Update only JoDiag's existing desktop shortcut, keeping its launch settings.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$icon = Join-Path $root 'jodiag\assets\jodiag.ico'
$expected = Join-Path $root '.venv\Scripts\pythonw.exe'
$shell = New-Object -ComObject WScript.Shell
$desktop = $shell.SpecialFolders.Item('Desktop')
$link = Join-Path $desktop 'JoDiag.lnk'
if (-not (Test-Path -LiteralPath $icon -PathType Leaf)) { throw 'JoDiag icon missing' }
if (-not (Test-Path -LiteralPath $link -PathType Leaf)) { Write-Host 'No existing JoDiag desktop shortcut; window icon is available.'; exit 0 }
$shortcut = $shell.CreateShortcut($link)
if ($shortcut.TargetPath -ne $expected -or $shortcut.Arguments -notmatch '(^|\s)-m\s+jodiag\.gui(\s|$)') { throw 'Existing shortcut does not target this JoDiag installation; no change made' }
$shortcut.IconLocation = "$icon,0"
$shortcut.Save()
$verified = $shell.CreateShortcut($link)
if ($verified.IconLocation -ne "$icon,0") { throw 'Shortcut icon verification failed' }
Write-Host 'JoDiag desktop shortcut icon updated and verified.'
