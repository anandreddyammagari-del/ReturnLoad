# Troubleshooting

| Symptom | What to check |
|---|---|
| Docker cannot connect | Start Docker Desktop in Linux container mode. Run docker compose config --quiet and docker compose ps. |
| API unavailable | Inspect docker compose logs --tail 80 backend and the [readiness response](http://127.0.0.1:8000/ready). Stop separate development servers occupying ports 8000 and 5173. |
| Database appears empty | Check .env volume settings and docker volume ls. Preserve backups. PostgreSQL and SQLite have independent records. |
| Missing SQLite columns | Back up the database. From backend run python -m alembic upgrade head with the project environment active. |
| No recommended loads | Check departure, pickup dates, capacity and existing reservations. Create a future trip and fresh shipment instead of deleting history. |
| A load has disappeared | Check Bookings. Requested inventory is reserved until accepted, cancelled or expired. Refresh inventory to process expiry. |
| Fleet cannot be solved | Select one trip per truck. Repeated trips for one vehicle in a single solve are rejected. |
| Rate limit or expired session | Wait one minute after repeated logins and sign in again. |
| Map tiles unavailable | The itinerary still works offline. Tiles require network access. Read the provider warning. |
| Location unavailable | Check active consent, booking state, browser permissions and HTTPS. Reconnect after re-enabling sharing. |
| Forecast unavailable | Verify model files and dependency versions. Retrain only from trusted input. Planning runs independently. |
| Browser checks fail to start | Check ports 5174 and 8011 and install Playwright Chromium from frontend. |
