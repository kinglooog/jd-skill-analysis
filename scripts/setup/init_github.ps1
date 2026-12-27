# 初始化 GitHub 仓库：配置凭据、git init、首次提交、创建公开仓库并推送。
# 用法：powershell -ExecutionPolicy Bypass -File scripts\setup\init_github.ps1 [-Repo jd-skill-analysis] [-Proxy http://127.0.0.1:7897]
param(
    [string]$Repo = "jd-skill-analysis",
    [string]$Proxy = "http://127.0.0.1:7897"
)
$ErrorActionPreference = "Continue"
$env:HTTPS_PROXY = $Proxy
$env:HTTP_PROXY = $Proxy
$env:PATH = "C:\Program Files\Git\cmd;" + $env:PATH   # gh 需要在 PATH 里找到 git
$gh = "C:\Program Files\GitHub CLI\gh.exe"
$git = "C:\Program Files\Git\cmd\git.exe"
$root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $root

& $gh auth setup-git
$login = (& $gh api user --jq .login).Trim()
$id = (& $gh api user --jq .id).Trim()
Write-Host "GitHub user: $login ($id)"

if (-not (Test-Path (Join-Path $root ".git"))) {
    & $git init -b main
}
& $git config user.name $login
& $git config user.email "$id+$login@users.noreply.github.com"
& $git config --local http.proxy $Proxy

& $git add -A
$staged = @(& $git diff --cached --name-only)
Write-Host "Staged files ($($staged.Count)):"; $staged | ForEach-Object { "  $_" }
if ($staged.Count -gt 0) {
    & $git commit -m "chore: init project (docs, setup scripts, config)" --quiet
}

# 仓库不存在时 gh 会报错，用退出码判断而不是让它中断脚本
& $gh api "repos/$login/$Repo" --jq .full_name 2>&1 | Out-Null
$existing = ($LASTEXITCODE -eq 0)
if (-not $existing) {
    & $gh repo create $Repo --public --source . --remote origin --push `
        --description "Job JD skill-demand analysis with a local small LLM (Qwen3.5-0.8B) and vector DB (Chroma)"
} else {
    & $git remote get-url origin 2>$null
    if ($LASTEXITCODE -ne 0) { & $git remote add origin "https://github.com/$login/$Repo.git" }
    & $git push -u origin main
}
& $gh repo view "$login/$Repo" --json url,visibility,defaultBranchRef --jq '"\(.url)  \(.visibility)  branch=\(.defaultBranchRef.name)"'
