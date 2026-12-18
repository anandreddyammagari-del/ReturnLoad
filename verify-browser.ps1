# Start an isolated API and Vite instance so test reservations never reach the saved demo.
$ErrorActionPreference = "Stop"
Push-Location $PSScriptRoot
$testContainer = $null
$before = @{}
foreach ($key in "E2E_API_URL","E2E_WEB_URL","E2E_DISPOSABLE") {
    $before[$key] = [Environment]::GetEnvironmentVariable($key)
}
try {
    docker compose build backend
    if ($LASTEXITCODE -ne 0) { throw "Backend build failed" }
    $project = (docker compose config --format json | ConvertFrom-Json).name
    $imageId = "$project-backend:latest"
    $env:E2E_API_URL = "http://127.0.0.1:8011"
    $env:E2E_WEB_URL = "http://127.0.0.1:5174"
    $env:E2E_DISPOSABLE = "true"
    $testContainer = docker run --rm -d -p 127.0.0.1:8011:8000 -e WEB_ORIGINS=$env:E2E_WEB_URL -e ENABLE_DEMO_DATA=true -e DATABASE_URL=sqlite:////tmp/browser.db $imageId
    if ($LASTEXITCODE -ne 0) { $testContainer=$null; throw "Test API could not start" }
    $ready=$false
    for ($i=0; $i -lt 40; $i++) {
        try { $ready = (Invoke-RestMethod "$env:E2E_API_URL/ready" -TimeoutSec 2).ready } catch { $ready=$false }
        if ($ready) { break }
        Start-Sleep -Seconds 1
    }
    if (-not $ready) { throw "Test API readiness failed" }
    Set-Location frontend
    npm run e2e -- --reporter=line
    if ($LASTEXITCODE -ne 0) { throw "Browser checks failed" }
} finally {
    if ($testContainer -match "^[a-f0-9]{64}$") { docker stop $testContainer | Out-Null }
    foreach ($key in $before.Keys) { [Environment]::SetEnvironmentVariable($key,$before[$key]) }
    Pop-Location
}