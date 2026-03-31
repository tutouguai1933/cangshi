$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

$gitignorePath = Join-Path $ProjectRoot ".gitignore"
if (-not (Test-Path $gitignorePath)) {
    Write-Host "缺少 .gitignore，当前目录还不适合直接发布到 GitHub。"
    exit 1
}

$gitRepoReady = $false
if (Get-Command git -ErrorAction SilentlyContinue) {
    try {
        $probe = git rev-parse --is-inside-work-tree 2>$null
        if ($LASTEXITCODE -eq 0 -and $probe -eq 'true') {
            $gitRepoReady = $true
        }
    }
    catch {
        $gitRepoReady = $false
    }
}

$targets = @(
    ".venv",
    ".pytest_cache",
    "data\app.db",
    "data\backups",
    "data\processed",
    "data\profiles",
    "tmp",
    "tmp_check",
    "xiaohongshu_test.db",
    "xiaohongshu-test.db",
    "tmp_uvicorn.err.log",
    "tmp_uvicorn.log"
)

$rows = @()
foreach ($target in $targets) {
    $fullPath = Join-Path $ProjectRoot $target
    $exists = Test-Path $fullPath
    $status = "不存在"
    if ($exists -and $gitRepoReady) {
        try {
            $check = git check-ignore $target 2>$null
            if ($LASTEXITCODE -eq 0 -and $check) {
                $status = "已忽略"
            }
            else {
                $status = "未忽略"
            }
        }
        catch {
            $status = "未验证"
        }
    }
    elseif ($exists) {
        $status = "未验证"
    }

    $rows += [PSCustomObject]@{
        Path = $target
        Exists = $exists
        Status = $status
    }
}

$rows | Format-Table -AutoSize

if ($gitRepoReady) {
    $uncovered = @($rows | Where-Object { $_.Exists -and $_.Status -eq "未忽略" })
    if ($uncovered.Count -gt 0) {
        Write-Host ""
        Write-Host "有本地文件存在，但还没有被 .gitignore 覆盖。"
        exit 1
    }
}
else {
    Write-Host ""
    Write-Host "当前还不是 git 仓库，已跳过真实 ignore 校验；等初始化 git 后再跑一次即可。"
}

Write-Host ""
Write-Host "发布检查通过：本地运行产物已经和源码分开。"
