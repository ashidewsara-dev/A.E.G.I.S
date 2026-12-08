$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host "A.E.G.I.S. setup" -ForegroundColor Cyan

if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
    Write-Host "Creating Python 3.12 virtual environment..."
    py -3.12 -m venv .venv
}

$Python = Join-Path $Root ".venv\Scripts\python.exe"
Write-Host "Installing backend dependencies..."
& $Python -m pip install --upgrade pip
& $Python -m pip install -r "backend\requirements.txt"

Write-Host "Installing the offline wake word (optional)..."
try {
    & $Python -m pip install -r "backend\requirements-wake.txt"
    if ($LASTEXITCODE -ne 0) { throw "pip failed" }
} catch {
    Write-Host "The wake word packages did not install. A.E.G.I.S. still works; it will listen for the name in speech instead." -ForegroundColor Yellow
}

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env. Add ANTHROPIC_API_KEY before using Online or Hybrid mode." -ForegroundColor Yellow
}

Write-Host "Installing frontend dependencies..."
Push-Location "frontend"
npm ci
Pop-Location

Write-Host "Setup complete. See README.md for how to start A.E.G.I.S." -ForegroundColor Green
