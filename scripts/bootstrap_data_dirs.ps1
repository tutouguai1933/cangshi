$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
$DataRoot = Join-Path $ProjectRoot "data"

New-Item -ItemType Directory -Force -Path (Join-Path $DataRoot "raw") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $DataRoot "processed") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $DataRoot "profiles") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $DataRoot "backups") | Out-Null

foreach ($path in @(
    (Join-Path $DataRoot ".gitkeep"),
    (Join-Path $DataRoot "raw\.gitkeep"),
    (Join-Path $DataRoot "processed\.gitkeep"),
    (Join-Path $DataRoot "profiles\.gitkeep"),
    (Join-Path $DataRoot "backups\.gitkeep")
)) {
    if (-not (Test-Path $path)) {
        New-Item -ItemType File -Path $path | Out-Null
    }
}

Write-Host "Bootstrapped data directories under $DataRoot"
