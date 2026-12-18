# Start DataWorkbench on this PC and expose it publicly over HTTPS with a free
# Cloudflare quick tunnel (no account, no card).
#
#   powershell -File deploy/start-public.ps1
#   powershell -File deploy/start-public.ps1 -NoBuild     # reuse images
#
# Requirements: Docker Desktop running, cloudflared installed
#   (winget install --id Cloudflare.cloudflared)
param(
    [switch]$NoBuild,
    [int]$FrontendPort = 3000
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker is not installed. Install Docker Desktop: https://www.docker.com/products/docker-desktop/"
}
docker info 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "Docker Desktop is not running. Start it (whale icon in the tray) and retry."
}
$cloudflaredCommand = Get-Command cloudflared -ErrorAction SilentlyContinue
$cloudflared = if ($cloudflaredCommand) { $cloudflaredCommand.Source } else { $null }
if (-not $cloudflared) {
    # Freshly installed by winget: the MSI updates PATH but existing shells do not see it.
    $candidates = @(
        (Join-Path $env:ProgramFiles "cloudflared\cloudflared.exe"),
        (Join-Path ${env:ProgramFiles(x86)} "cloudflared\cloudflared.exe")
    )
    $cloudflared = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $cloudflared) {
    throw "cloudflared is not installed. Run: winget install --id Cloudflare.cloudflared"
}

# 1. Open the tunnel first so the app origin is known before the backend starts.
$log = Join-Path $env:TEMP "dw-cloudflared.log"
$pidFile = Join-Path $env:TEMP "dw-cloudflared.pid"
if (Test-Path $pidFile) {
    $oldPid = Get-Content $pidFile
    Stop-Process -Id $oldPid -Force -ErrorAction SilentlyContinue
}
Remove-Item $log -ErrorAction SilentlyContinue
Write-Host "Opening a Cloudflare quick tunnel to http://localhost:$FrontendPort ..."
$tunnel = Start-Process -FilePath $cloudflared `
    -ArgumentList @("tunnel", "--url", "http://localhost:$FrontendPort", "--logfile", $log, "--loglevel", "info") `
    -PassThru -WindowStyle Hidden

$url = $null
for ($i = 0; $i -lt 60 -and -not $url; $i++) {
    Start-Sleep -Seconds 1
    if (Test-Path $log) {
        $match = Select-String -Path $log -Pattern "https://[a-z0-9-]+\.trycloudflare\.com" | Select-Object -First 1
        if ($match) { $url = $match.Matches[0].Value }
    }
}
if (-not $url) {
    Stop-Process -Id $tunnel.Id -Force -ErrorAction SilentlyContinue
    throw "Could not obtain a tunnel URL. See $log"
}
$tunnel.Id | Set-Content $pidFile
Write-Host "Public URL: $url" -ForegroundColor Green

# 2. The browser origin must pass the backend CSRF origin check.
$env:CORS_ORIGINS = "$url,http://localhost:$FrontendPort"
$env:TRUSTED_HOSTS = "*"

# 3. Start the containers.
$arguments = @("-f", "docker-compose.public.yml", "up", "-d")
if (-not $NoBuild) { $arguments += "--build" }
docker compose @arguments
if ($LASTEXITCODE -ne 0) {
    throw "docker compose failed. Check the output above."
}

Write-Host ""
Write-Host "DataWorkbench is starting." -ForegroundColor Green
Write-Host "  Public:  $url"
Write-Host "  Local:   http://localhost:$FrontendPort"
Write-Host "First visit: create the owner account."
Write-Host "Stop with: powershell -File deploy/stop-public.ps1"
Write-Host "The URL changes every time you start the tunnel; the PC must stay on."
