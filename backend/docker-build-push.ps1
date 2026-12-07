# Build and push Voice2Fix Backend Docker image ONLY (context = repo root, never bakes .env secrets)
param(
    [string]$ImageRepo = "pranav16143/voice2fix-backend",
    [string]$Tag = "latest"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

Write-Host "Building $ImageRepo`:$Tag from $RepoRoot ..." -ForegroundColor Cyan
docker build -f backend/Dockerfile -t "$ImageRepo`:$Tag" -t "$ImageRepo`:v1.0.0" .

Write-Host "Pushing $ImageRepo`:$Tag and $ImageRepo`:v1.0.0 ..." -ForegroundColor Cyan
docker push "$ImageRepo`:$Tag"
docker push "$ImageRepo`:v1.0.0"

Write-Host "Done! Run container cleanly with runtime secrets:" -ForegroundColor Green
Write-Host "  docker run -d --name voice2fix-backend -p 8000:8000 --env-file backend/.env -v voice2fix_data:/app/data $ImageRepo`:$Tag"
