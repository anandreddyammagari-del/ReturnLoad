# Start ReturnLoad on Windows

Start Docker Desktop using Linux containers. From PowerShell in the folder containing docker-compose.yml run

```powershell
docker compose up -d --build --wait
docker compose ps
Invoke-RestMethod http://127.0.0.1:5173/ready
```

Once the core services are healthy, open the [dashboard](http://127.0.0.1:5173) or [Swagger](http://127.0.0.1:5173/docs) via the Nginx reverse proxy. PostgreSQL and Redis stay inside Docker. In local dev mode (`ENABLE_DEMO_DATA=true`), the default owner signs in automatically. See the [demo guide](docs/DEMO_GUIDE.md) for credentials and booking steps.

## Optional live OpenStreetMap routing (OSRM)

Build the cropped Hyderabad–Vijayawada–Warangal–Guntur OSRM graph (downloads Southern India OSM extract into `storage/osrm/`) and start the `osrm` profile:

```powershell
.\scripts\setup-osrm.ps1 -Mode corridor
$env:ROUTING_PROVIDER="osrm"; docker compose --profile osrm up -d --wait
```

Note: OSRM uses OpenStreetMap `car.lua`; bridge clearances, axle weights, and heavy-truck bans are flagged as unverified.

## Clean real-world production mode (no demo accounts)

Copy `.env.production.example` to `.env`, set a strong random `RETURNLOAD_SECRET` (`>= 32` chars) and `POSTGRES_PASSWORD`, and launch with the production override (sets `ENABLE_DEMO_DATA=false`, `VITE_DEMO=false`, `APP_ENV=production`):

```powershell
docker compose -f docker-compose.yml -f docker-compose.prod.yml --profile osrm up -d --build --wait
```

Stop with `docker compose stop` and restart with `docker compose start`. Preserve any existing .env file. It can identify the PostgreSQL volume.

## Optional development without Docker

Use Python 3.12 and a recent Node installation. This path has a separate returnload.db at the project root. Stop the containers first to release ports.

```powershell
Set-Location backend
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m alembic upgrade head
.\.venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

From a second terminal in the project root run

```powershell
Set-Location frontend
npm ci
npm run dev -- --host 127.0.0.1
```

Local Python reads process environment variables. Docker Compose reads .env. See [troubleshooting](TROUBLESHOOTING.md).
