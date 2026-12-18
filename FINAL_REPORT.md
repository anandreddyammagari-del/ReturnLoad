# ReturnLoad · Completion report

**18 December 2026 | B.Tech AIML | Hyderabad–Vijayawada freight corridor**

[Open the local dashboard](http://127.0.0.1:5173) · [Start the project](QUICK_START.md) · [Demonstrate it](docs/DEMO_GUIDE.md) · [Read the academic report](docs/PROJECT_REPORT.md)

**Ready for a local academic demonstration.** The strongest result is a measured trade-off. Across 20 matched synthetic workloads (`(1,3)` to `(4,12)`, 5 timed repeats each = 400 runs), route selection added ₹1,281.54 per case over greedy matching (₹18,794.94 vs ₹17,513.40). Its median runtime was about 25 times as long (239.913 ms vs 9.581 ms). Estimated full return-trip contribution turned positive (+₹469.11) once 4-truck/12-load consolidation was included, while remaining negative for all baseline heuristics. All findings come from synthetic shipments, payments and trips.

## 1. Features implemented

A carrier can register vehicles, schedule returns, inspect load suitability, plan stops and request reservations. A shipper can post freight, accept bookings, follow a shared trip and record completion. Administrators can inspect health and review suspicious records. The system includes private documents, notifications, historical CSV validation, demand evaluation and saved benchmark records.

What-if comparisons vary fuel price, vehicle availability, demand, detour, capacity, deadlines, costs and delay. A revised plan can omit cancelled freight, consider new loads and flag work displaced by an unavailable vehicle. Operational changes still require authorized booking actions. CSV exports cover earnings, fleet trips, strategy comparisons, environmental estimates and benchmarks. The report view uses the browser's print and PDF facility.

## 2. Bugs fixed

The planner now charges the extra trip cost once, checks combined occupancy after each stop and preserves active commitments. The booking service rejects conflicting reservations, expired requests and mismatched retries. Revenue uses completed records. Cost sharing counts all completed loads on each trip even in a shipper-specific report. The interface handles API outages and small screens. [The audit register](AUDIT_REPORT.md) links findings to fixes and open risks.

## 3. Security improvements

Public registration is limited to owners and shippers. Password checks reject unknown formats. Refresh sessions rotate under a database lock. Production startup rejects enabled demo data and weak signing configuration. Tracking checks consent and authorization repeatedly. Revocation removes history. The server checks document ownership, type signatures and size. Historical CSV confirmation requires a digest of the reviewed bytes.

The final [Python dependency scan](artifacts/image-audit.json) and [npm scan](artifacts/npm-audit.json) reported zero known findings for the scanned sets. This excludes host and base-image packages. Read the [security notes](SECURITY.md) and [threat model](THREAT_MODEL.md).

## 4. Optimization improvements

The planner generates feasible pickup and delivery orders, simulates arrival and occupancy, then uses OR-Tools CP-SAT to choose disjoint truck routes. It can leave loads unassigned. An independent check of published stops and a second route calculation protect the output. The greedy candidate remains available when search is restricted. A proof requires a complete modeled search and solver proof. [Algorithm notes](docs/ALGORITHMS.md) explain limits, score weights and the cost formula.

## 5. Frontend improvements

Trip selection drives recommendations and maps. The interface shows feasibility, rejection reasons, stop order, cost differences, assignment changes and solver status. Controls support role handoff, tracking, reports, mobile navigation and selected English, Hindi and Telugu labels. Some form text remains English. Browser speech navigation has a manual alternative.

## 6–7. Tests and measured coverage

| Local check | Result |
|---|---|
| PostgreSQL 16 / PostGIS | 48 passed. Each of two concurrent booking races yielded one HTTP 200 and one 409 |
| SQLite | 46 passed. The two PostgreSQL-specific races were skipped |
| Backend statement coverage on PostgreSQL | 1,708 / 2,023 = 84.43%. Fleet planner 92%, main API 82%, routing 79%, security 90%, ML training 89% |
| Vitest | 6 passed |
| Chromium Playwright | 5 passed |
| Production frontend build | Passed |

The database runs overlap. [Test report](docs/TEST_REPORT.md) · [Run excerpts](artifacts/test-results.txt) · [Coverage by file](artifacts/coverage.txt). No frontend coverage percentage was measured. The CI workflow was defined and equivalent checks ran locally. A hosted CI run remains unverified.

## 8. Benchmark results

Five seeds × four workload sizes (`(1,3)`, `(2,6)`, `(3,9)`, `(4,12)`) × four policies produced 80 plans with 5 timed repeats per case (400 runs). The workload offered 150 shipments across 20 cases. Each policy received identical inputs within a case.

| Policy | Mean incremental benefit | Median time | Planned loads | Mean empty share |
|---|---:|---:|---:|---:|
| Empty | ₹0 | 0.513 ms | 0 | 100% |
| First feasible | ₹9,203.34 | 0.510 ms | 50 | 16.36% |
| Greedy | ₹17,513.40 | 9.581 ms | 80 | 13.49% |
| Route selection | ₹18,794.94 | 239.913 ms | 89 | 12.81% |

Route selection improved 14 cases and tied 6. It retains the greedy plan as an option. Five optimized cases had a proof and 15 were restricted. The implemented checks detected zero violations across 80 plans. Mean full-trip contribution was **+₹469.11** for route selection (versus **−₹812.43** for greedy). Average modeled CO₂ was 482.95 kg versus 471.25 kg for returning empty and 486.33 kg for greedy. Detours increased total travel relative to returning empty even as empty kilometres fell, though route selection emitted less CO₂ than greedy by consolidating stops better. [Method and charts](docs/BENCHMARK_RESULTS.md) · [Raw CSV](artifacts/benchmark.csv) · [Raw JSON](artifacts/benchmark.json).

## 9. Machine learning

Daily city counts include zero-demand dates. A chronological split produced 7,488 training and 1,885 holdout rows from 500 synthetic shipments. The training mean had the lowest MAE and RMSE at 0.10086 and 0.22649. Random Forest scored 0.12456 and 0.26408. XGBoost scored 0.11180 and 0.23209. The planner operates independently. Pricing uses a formula and anomaly review uses rules. [Evaluation](docs/ML_MODELS.md) · [Data and import guide](DATASET_DOCUMENTATION.md).

## 10. Docker and local data

Compose configuration, builds, startup, restart, Nginx same-origin edge proxy (with dynamic Docker DNS resolver), and readiness passed. PostgreSQL/PostGIS, Redis, FastAPI, Nginx, and the live `--profile osrm` container (`corridor.osrm` from Southern India OpenStreetMap data) were verified healthy (`routing_health.active_provider="osrm"`, NH65 Vijayawada–Hyderabad `274.91 km` with `4,122` GeoJSON points). Alembic reached `0004_real_world` (`organizations`, `drivers`, `invoices`, stop `service_minutes`, vehicle `gross_weight_limit_tonnes`/`axle_count`, document `sha256`) on fresh and existing databases. A separate PostgreSQL restore returned five user rows. The running API also loaded a synthetic forecast artifact. Private uploads persist separately from PostgreSQL. The deployment uses loopback web ports and internal database ports, plus `docker-compose.prod.yml` for clean non-demo deployments.

**On this computer**, preserve the private .env file. It reuses the existing database volume. A clean install chooses a new named volume. The earlier SQLite and PostgreSQL snapshots are under storage/backups and may contain obsolete demo credentials. Keep them private. The migration preserved history and converted legacy demo password records to hashes. An early workflow check also added a synthetic booking and a simulated location to the existing demo. The final write tests used isolated databases. Local Python tooling and Playwright Chromium were installed for verification. [Deployment and recovery](docs/DEPLOYMENT.md).

## 11. Screens and workflows verified

Chromium checked 390 and 1440 px layouts, role switching, navigation in three languages, the fleet screen, load search, map, posting, bookings, calculator, reports, comparisons, forecasts, tracking and staff review. The end-to-end browser test took a new shipment through completion, checked shipper access to a simulated point, revoked tracking, previewed email, downloaded earnings and generated PDF bytes. An outage test verified the error state. This does not establish that every browser, control or print layout has been tested.

## 12. Files created or updated

The checkout began without a committed baseline. The following is a map of the work by responsibility. The [file inventory](artifacts/file-inventory.txt) lists the included paths.

| Area | Main files |
|---|---|
| Fleet and routing | [Fleet solver](backend/app/fleet_optimization.py), [route provider](backend/app/routing.py), [compatibility optimizer](backend/app/optimization.py), [benchmark](benchmarks/run_benchmark.py) |
| API and persistence | [Application](backend/app/main.py), [security](backend/app/security.py), [email adapter](backend/app/notification_mail.py), [schema upgrade](backend/migrations/versions/0002_operations.py) |
| Data | [Training](backend/app/ml/train_forecast.py), [metadata](artifacts/metadata.json), saved model bundles, benchmark tables and SVGs |
| UI | [Dashboard](frontend/src/main.tsx), [load row](frontend/src/LoadRow.tsx), [plan details](frontend/src/PlanDetails.tsx), [helpers](frontend/src/logic.ts), [styles](frontend/src/style.css) |
| Verification | [Hardening tests](backend/tests/test_hardening.py), [migration tests](backend/tests/test_migrations.py), [browser workflow](frontend/e2e/booking.spec.ts), [isolated runner](verify-browser.ps1), [CI](.github/workflows/ci.yml) |
| Operations and guides | [Compose](docker-compose.yml), [environment sample](.env.example), [Python constraints](backend/runtime-linux.lock), [architecture](ARCHITECTURE.md), [database](docs/DATABASE_DESIGN.md), [API](docs/API_DOCUMENTATION.md), [status](DEVELOPMENT_STATUS.md) |

## 13–14. Partial work and unresolved dependencies

| State | Boundary |
|---|---|
| Implemented with limits | One trip per truck per solve, restricted enumeration for larger sets, and fixed-axis box dimensions. Live OSRM routing uses `car.lua` (corridor graph built via `scripts/setup-osrm.ps1`); no indexed PostGIS spatial corridor index or certified heavy-truck routing profile (bridge weight, vertical clearance, axle limits). |
| Implemented, external credentials/hardware needed | Live SMTP delivery requires real SMTP server credentials (`SMTP_HOST`/`SMTP_USER`/`SMTP_PASS`). Continuous browser GPS (`watchPosition`) and Web Speech voice navigation depend on device sensors/HTTPS in non-localhost deployments. |
| Requires further engineering | External payment gateway settlement & webhook reconciliation, enterprise malware AV scanning on uploaded PODs, centralized load balancing / horizontal WS pubsub, automated accessibility/load testing. Python deprecation and Vite chunk-size warnings remain. |
| Unavailable | Real carrier datasets, live paid SMS gateway, payment settlement, and public TLS cloud hosting (no paid infrastructure provisioned). |

## 15–16. Startup and local sign-in

Start Docker Desktop in Linux container mode. Run from the project root in PowerShell.

```powershell
docker compose up -d --build --wait
docker compose ps
Invoke-RestMethod http://127.0.0.1:5173/ready
```

Open [ReturnLoad](http://127.0.0.1:5173) or [interactive API documentation](http://127.0.0.1:5173/docs). Use **demo123** for each synthetic account. The default role is truck owner.

| Truck owner | Shipper | Administrator |
|---|---|---|
| owner@returnload.local | shipper@returnload.local | admin@returnload.local |

Additional corridor accounts are corridor@returnload.local and foods@returnload.local. Use these credentials only for the private demo. Stop with `docker compose stop`. See [troubleshooting](TROUBLESHOOTING.md).

## 17. Five-minute demonstration

1. Choose an upcoming Vijayawada → Hyderabad trip with available capacity. If necessary create a new trip for tomorrow.
2. Switch to Shipper and post a uniquely named 1 t, 2 m³ general load for ₹2,500 with deadlines after departure.
3. Return to Truck owner, find the load and compare its recommendation with an infeasible alternative. Select **Plan selected route** and explain the stop times and remaining capacity.
4. Request booking. Switch to Shipper to accept and return to Truck owner to confirm.
5. Re-select that trip if the role switch reset the selection. Enable sharing and send a simulated point. Show it as the shipper, then revoke sharing as owner.
6. Progress through pickup, transit and delivery. Complete as shipper. Show the earnings record and export CSV.
7. Compare the four policies in Reports. Change the fuel price or available vehicle list. Explain why reviewing a proposal leaves bookings unchanged.
8. Finish with the synthetic benchmark and the historical mean's lower error. The [full walkthrough](docs/DEMO_GUIDE.md) includes timing guidance.

## 18. Resume wording

**ReturnLoad | Python, FastAPI, OR-Tools, PostgreSQL, React, Docker**

- Built a multi-vehicle return-freight planner with paired pickups, time windows, route validation and explainable cost comparisons.
- Evaluated four strategies on 20 matched synthetic workloads (80 rows / 400 timed runs). Constraint-based route selection improved estimated incremental benefit by ₹1,281.54 per case over greedy matching (₹18,794.94 vs ₹17,513.40) and turned mean full-trip net contribution positive (+₹469.11), at ~25× higher median runtime.
- Tested transactional booking protection with synchronized PostgreSQL processes and verified end-to-end carrier–shipper booking, GST invoicing, and tracking workflows in Chromium Playwright. Measured 84.43% backend statement coverage (48 passed on PostgreSQL 16).
- Compared Random Forest and XGBoost with a chronological historical-mean baseline and documented the baseline's lower holdout error.

## 19. Professor presentation

> A truck has to return to Hyderabad anyway. I ask which freight can fit into that trip and how much it adds after the extra driving cost. I simulate each stop, then let a constraint solver choose compatible routes across trucks. When a carrier requests a booking, the database checks availability again. In my synthetic experiment the solver improved nine cases and tied six, at a higher runtime. The full trip still lost money on average. My forecasting models also lost to a simple mean. Those results show what the prototype can demonstrate and what still needs real carrier data.

## 20. Interview preparation

Use the [108-question interview guide](docs/INTERVIEW_GUIDE.md). Start with questions 1–22 for the project explanation, 51–70 for the solver, 71–85 for geography and transactions, and 86–108 for security, evaluation and deployment. Rehearse the cost example and both negative results without reading the slides.
