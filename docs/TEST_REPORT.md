# Local verification · 18 December 2026

| Run | Measured result |
|---|---|
| PostgreSQL 16 / PostGIS | 48 passed, including two multi-process concurrent booking race tests, stop service times, multi-tenant org scoping, drivers, password change, and GST invoices |
| SQLite | 46 passed, two PostgreSQL-only concurrency tests skipped |
| Backend statement coverage on PostgreSQL | 1,708 of 2,023 statements, 84.43% |
| Fleet planning / main API / analytics | 92% / 82% / 100% |
| Training / routing / security | 89% / 79% / 90% |
| Compatibility optimizer / notification adapter | 95% / 100% |
| Vitest | 6 passed, including three component checks (`LoadRow` & `logic`) |
| Playwright Chromium | 5 passed, covering 390 px & 1440 px screens, scoring weights, demand prediction, booking lifecycle, GST invoice issue & mark paid, tracking, CSV & PDF, and API outage |
| Production frontend build / Compose | Vite and image builds passed. Nginx reverse-proxy `/ready` returned `{"ready": true, "database": "ok", "redis": "ok"}`. All four Compose services healthy |
| Migrations | New and existing SQLite and PostgreSQL databases reached `0004_real_world` |
| Frontend dependency scan (`npm audit`) | 0 vulnerabilities across 169 audited packages |

[Run excerpts](../artifacts/test-results.txt) · [Statement coverage](../artifacts/coverage.txt) · [JSON detail](../artifacts/coverage.json)

The two backend runs exercise substantially the same suite. Do not add the counts to infer unique tests. The coverage denominator is backend/app. It excludes frontend code, migration scripts and test helpers. Coverage measures executed statements. Assertions and edge cases still need review.

## Integrity checks

Each race used two spawned processes with separate database connections synchronized at a barrier. In one case they requested the same shipment. In the other, two different 7 t shipments competed for one 10 t vehicle on a trip whose detour allowance ruled out a second run. Each pair returned one HTTP 200 and one 409. Redis was disabled. This tests transactional exclusion under contention, with no sustained throughput measurement.

For five seeded two-truck, two-load cases, an exhaustive test tried every assignment including omission and all permutations of pickup and delivery events. The solver matched the best feasible benefit. The test shares the leg evaluator, so separate tests cover occupancy, precedence, capacity reuse, deadlines, detours, cargo, provider failure and timeout. The planner replays selected orders before returning a validated result.

Other tests cover reservation expiry, retry keys, combined bookings, authorization, refresh handling, consent withdrawal and socket disconnects, document access, CSV confirmation, model availability, time splits, estimated earnings and mocked SMTP. The migration test retains a cancelled booking across 0001 → 0002, repeats the upgrade and verifies active uniqueness. Two production startup tests reject demo data and a short secret.

## User workflows

- At 390 and 1440 CSS pixels, Chromium visited overview, fleet, return loads, shipments, bookings, calculator, reports, demand, tracking and staff review. It checked three role views, English, Telugu and Hindi navigation, page overflow, route map visibility and comparison results.
- One browser scenario posted freight, planned and booked it, shared a simulated position, checked shipper access and revocation, previewed a notification, progressed to completion and downloaded earnings. The PDF check confirmed Chromium produced PDF bytes. It did not review every page layout.
- An API workflow exercised shipment creation, route selection, booking, acceptance, location and earnings. A separate browser test simulated a login outage.

## Repeat locally

From backend in a fresh Python 3.12 environment with DATABASE_URL unset, run the following for the temporary SQLite suite.

```powershell
python -m pip install -r requirements.txt coverage
python -m pytest -q
```

For PostgreSQL use a fresh disposable database named rl_validation. The Compose database has no host port. Run the following inside a development environment with database network access. Set DATABASE_URL to a SQLAlchemy postgresql+psycopg URL ending in /rl_validation and use a fresh schema for each run. See the [CI job](../.github/workflows/ci.yml) for an isolated example. Tests insert synthetic records.

```powershell
$env:AUTO_CREATE_SCHEMA="false"
$env:ENABLE_DEMO_DATA="true"
python -m alembic upgrade head
python -m coverage run --source=app -m pytest -q
python -m coverage report -m
python -m coverage json -o ../artifacts/coverage.json
```

For client and browser checks start from the repository root with Docker running.

```powershell
Set-Location frontend
npm ci
npm test
npm run build
npx playwright install chromium
Set-Location ..
.\verify-browser.ps1
```

The wrapper uses a disposable SQLite API on 8011 and Vite on 5174. It stops the test container on exit. A direct npm run e2e skips write tests unless E2E_DISPOSABLE=true. Set that flag only for an isolated environment. The CI definition has not been run on a remote runner here.

Live Docker OSRM verification (`docker compose --profile osrm up -d --wait` with `ROUTING_PROVIDER=osrm`): `returnload-osrm-1` healthy after extracting/partitioning/customizing the Hyderabad–Vijayawada–Warangal–Guntur OSM corridor (`corridor.osm.pbf`); `/api/v1/admin/system-health` reported `active_provider: "osrm"`, `healthy: true`, `fallback_active: false`; `Network.leg` and `routing.geometry` returned `274.91 km` (`3.71 h`) and `4,122` GeoJSON road points between Vijayawada and Hyderabad.

Python deprecation and frontend bundler warnings remain. No live SMTP credentials, SMS gateway, payment settlement gateway, certified heavy-truck routing profile, physical GPS hardware, voice-recognition hardware, formal accessibility audit, external security assessment or load test was used.

