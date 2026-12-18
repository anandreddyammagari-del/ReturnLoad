param(
  [ValidateSet("corridor", "southern-zone")]
  [string]$Mode = "corridor"
)
$ErrorActionPreference = "Stop"
$dir = Join-Path $PSScriptRoot "..\storage\osrm"
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$absDir = (Resolve-Path $dir).Path
$rawPbf = Join-Path $absDir "southern-zone-latest.osm.pbf"

if (-not (Test-Path $rawPbf) -or (Get-Item $rawPbf).Length -lt 100000000) {
  Write-Host "Downloading Geofabrik Southern India OSM extract (~562 MB)..."
  curl.exe -fSL -A "ReturnLoad-OSM-Setup/1.0" "https://download.geofabrik.de/asia/india/southern-zone-latest.osm.pbf" -o $rawPbf
  if ($LASTEXITCODE -ne 0) { throw "Geofabrik download failed" }
}

$targetPbf = Join-Path $absDir "corridor.osm.pbf"
if ($Mode -eq "corridor") {
  Write-Host "Cropping Hyderabad-Vijayawada-Warangal-Guntur corridor (78.0,16.1,81.3,18.3)..."
  docker run --rm --entrypoint /bin/sh -v "${absDir}:/data" ghcr.io/project-osrm/osrm-backend:latest -c "apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq osmium-tool >/dev/null && osmium extract -b 78.0,16.1,81.3,18.3 /data/southern-zone-latest.osm.pbf -o /data/corridor.osm.pbf --overwrite"
  if ($LASTEXITCODE -ne 0) {
    Write-Warning "Osmium crop unavailable; falling back to full southern-zone PBF."
    Copy-Item $rawPbf $targetPbf -Force
  }
} else {
  Copy-Item $rawPbf $targetPbf -Force
}

Write-Host "Running osrm-extract..."
docker run --rm -v "${absDir}:/data" ghcr.io/project-osrm/osrm-backend osrm-extract -p /opt/car.lua /data/corridor.osm.pbf
if ($LASTEXITCODE -ne 0) { throw "osrm-extract failed" }

Write-Host "Running osrm-partition..."
docker run --rm -v "${absDir}:/data" ghcr.io/project-osrm/osrm-backend osrm-partition /data/corridor.osrm
if ($LASTEXITCODE -ne 0) { throw "osrm-partition failed" }

Write-Host "Running osrm-customize..."
docker run --rm -v "${absDir}:/data" ghcr.io/project-osrm/osrm-backend osrm-customize /data/corridor.osrm
if ($LASTEXITCODE -ne 0) { throw "osrm-customize failed" }

Write-Host "OSRM road graph ready in $absDir. Start with:"
Write-Host '$env:ROUTING_PROVIDER="osrm"; docker compose --profile osrm up -d --wait'
