# Build the Docker images for linux/arm64 (QEMU emulation on x86_64 hosts).
# Usage (from the repository root):
#   powershell -File scripts/verify-arm64.ps1
#   powershell -File scripts/verify-arm64.ps1 -StartBackend
param(
    [switch]$StartBackend
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "== Building backend for linux/arm64 ==" -ForegroundColor Cyan
docker buildx build --platform linux/arm64 -t dataworkbench-backend:arm64 ./backend --load
if ($LASTEXITCODE -ne 0) { throw "ARM64 backend build failed" }

Write-Host "== Building frontend for linux/arm64 ==" -ForegroundColor Cyan
docker buildx build --platform linux/arm64 -t dataworkbench-frontend:arm64 ./frontend --load
if ($LASTEXITCODE -ne 0) { throw "ARM64 frontend build failed" }

Write-Host "ARM64 image builds succeeded." -ForegroundColor Green

if ($StartBackend) {
    Write-Host "== Starting the ARM64 backend under emulation on port 8010 ==" -ForegroundColor Cyan
    docker rm -f dw-arm64-check 2>$null | Out-Null
    docker run -d --name dw-arm64-check --platform linux/arm64 -p 8010:8000 `
        -e AUTH_REQUIRED=false dataworkbench-backend:arm64 | Out-Null
    $healthy = $false
    for ($i = 0; $i -lt 60; $i++) {
        Start-Sleep -Seconds 3
        try {
            $response = Invoke-RestMethod http://127.0.0.1:8010/api/v1/health -TimeoutSec 5
            if ($response.status -eq "ok") { $healthy = $true; break }
        } catch {
            # still starting (emulation is slow)
        }
    }
    docker logs --tail 20 dw-arm64-check
    docker rm -f dw-arm64-check | Out-Null
    if ($healthy) {
        Write-Host "ARM64 backend started and reported healthy under emulation." -ForegroundColor Green
    } else {
        throw "ARM64 backend did not become healthy under emulation"
    }
}
