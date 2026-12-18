# Deployment and recovery

```mermaid
flowchart TB
 Browser --> Edge[Nginx Edge Proxy 80 / 5173]
 Edge --> Web[React Static Bundle]
 Edge --> API[FastAPI Backend 8000]
 API --> DB[(PostgreSQL and PostGIS)]
 API --> Redis[(Redis login counters)]
 API --> Files[Private storage volume]
 API --> Models[Read-only artifacts]
 API -. optional profile .-> OSRM[OSRM Road Router 5000]
```

For local use follow [Quick start](../QUICK_START.md). The backend waits for PostgreSQL and Redis, applies Alembic (through `0004_real_world`), starts the background maintenance loop (`MAINTENANCE_INTERVAL_SECONDS=60`), and launches Uvicorn. Nginx serves the SPA and reverse-proxies `/api/`, `/ws/`, `/health`, `/ready`, `/docs`, and `/openapi.json` on the same origin, enforcing a 6 MB upload body bound and Content-Security-Policy headers. Database and Redis ports remain internal. Use `docker compose stop` and `docker compose start` to retain the current database container. Never use `docker compose down -v` on data you want to keep.

## Real-world production Compose (`docker-compose.prod.yml`)

1. Copy `.env.production.example` to `.env.production` and set strong random values for `POSTGRES_PASSWORD` and `RETURNLOAD_SECRET` (32+ chars), `APP_ENV=production`, `ENABLE_DEMO_DATA=false`, `AUTO_CREATE_SCHEMA=false`, and `WEB_ORIGINS=https://your-domain`.
2. Leave `VITE_API_URL=` empty so the browser communicates over same-origin HTTPS/WSS through Nginx (place a TLS terminator such as Caddy/Traefik/Cloud LB in front of port 80).
3. To enable real OpenStreetMap road routing (`ROUTING_PROVIDER=osrm`), run `.\scripts\setup-osrm.ps1 -Mode corridor` (or `-Mode southern-zone` for full South India coverage) and start with the `osrm` profile:
   ```powershell
   docker compose -f docker-compose.yml -f docker-compose.prod.yml --env-file .env.production --profile osrm up -d --build --wait
   ```
4. The demo `docker-compose.yml` is for local development only. Build with the frontend lockfile and `backend/runtime-linux.lock` on Linux x86-64. Pin base image digests and scan OS packages before release.

The optional `OSRM_BASE_URL` defaults to `http://osrm:5000` on the internal Docker network when using the `osrm` profile. Location retention defaults to 30 days (`TRACKING_RETENTION_DAYS`). A background asyncio worker prunes expired events and releases expired reservations periodically alongside startup/read hooks.
## Notification delivery

The notification email endpoint defaults to a local preview. To configure optional delivery, set SMTP_HOST, SMTP_PORT (465 by default), SMTP_USERNAME, SMTP_PASSWORD, SMTP_FROM and a comma-separated SMTP_RECIPIENTS allowlist. The signed-in recipient can request delivery of their own notification with POST /api/v1/notifications/{id}/email?send=true. The adapter uses SMTP over TLS and blocks demo addresses. Only the preview and a mocked SMTP transport were tested. No live mail was sent. SMS is unavailable.

## Backup drill

Run from PowerShell. Choose a fresh restore database name each time. The custom-format dump is copied as binary to avoid shell text encoding.

```powershell
docker compose exec -T db pg_dump -U returnload -Fc -f /tmp/returnload.dump returnload
docker compose cp db:/tmp/returnload.dump ./returnload.dump
docker compose exec -T db createdb -U returnload restore_trial
docker compose exec -T db pg_restore -U returnload --exit-on-error -d restore_trial /tmp/returnload.dump
docker compose exec -T db psql -U returnload -d restore_trial -c "SELECT count(*) FROM users"
```

A separate database restore succeeded with five account rows. Back up private storage and model artifacts separately. Encrypt backups and reconcile booking and document counts before cutover. A schema downgrade that loses history is intentionally unsupported.

