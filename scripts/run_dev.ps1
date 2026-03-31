$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$pythonCheck = conda run -n cangshi python -c "import fastapi, uvicorn" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "FastAPI/uvicorn not installed yet."
    Write-Host "Install requirements into the cangshi conda environment first."
    exit 1
}

conda run -n cangshi python -m uvicorn services.api.main:app --reload
