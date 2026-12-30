# Run from the project folder:  powershell -ExecutionPolicy Bypass -File scripts\install.ps1
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
function Check { if ($LASTEXITCODE -ne 0) { throw "The previous step failed." } }

Set-Location "$root\backend"
if (-not (Test-Path .venv)) { py -3 -m venv .venv; Check }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt; Check
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
Write-Host "Downloading the speech recognition model (one time)..."
.\.venv\Scripts\python.exe -c "from faster_whisper import WhisperModel; WhisperModel('base.en', device='cpu', compute_type='int8')"; Check

Set-Location "$root\frontend"
npm install; Check
npm run build; Check

$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut("$([Environment]::GetFolderPath('Desktop'))\AEGIS.lnk")
$link.TargetPath = "$root\backend\.venv\Scripts\pythonw.exe"
$link.Arguments = "`"$root\backend\run_agent.pyw`" --show"
$link.WorkingDirectory = "$root\backend"
$link.Save()
Write-Host "Done. Put your API key in backend\.env, then double-click the AEGIS shortcut."
