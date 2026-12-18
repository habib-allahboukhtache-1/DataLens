# Stop the card-free public deployment (containers + Cloudflare tunnel).
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$pidFile = Join-Path $env:TEMP "dw-cloudflared.pid"
if (Test-Path $pidFile) {
    $tunnelPid = Get-Content $pidFile
    Stop-Process -Id $tunnelPid -Force -ErrorAction SilentlyContinue
    Remove-Item $pidFile -ErrorAction SilentlyContinue
    Write-Host "Tunnel stopped."
}

# `down` (without -v) keeps the data volume.
docker compose -f docker-compose.public.yml down
Write-Host "Containers stopped. Your data volume is preserved."
