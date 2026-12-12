# Installs dependencies and creates missing .env files. Safe to run again.
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)

function Invoke-Step([string]$Name, [scriptblock]$Command) {
    Write-Host "==> $Name"
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "$Name failed" }
}

foreach ($tool in 'uv', 'npm') {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        throw "$tool was not found. Install it, then restart VS Code."
    }
}

Invoke-Step 'Python packages' { uv sync --all-packages }
Invoke-Step 'Root npm packages' { npm install }
Invoke-Step 'Mock Okta database' { uv run python mock-okta/manage.py migrate --verbosity 0 }
Invoke-Step 'Backend database' { uv run python backend/manage.py migrate --verbosity 0 }
if (Test-Path 'frontend/package.json') {
    Invoke-Step 'Frontend npm packages' { npm install --prefix frontend }
}

foreach ($dir in 'mock-okta', 'backend', 'frontend') {
    if (-not (Test-Path "$dir/.env")) {
        Copy-Item "$dir/.env.example" "$dir/.env"
        Write-Host "==> Created $dir/.env"
    }
}
Write-Host 'Setup complete.'
