# ReturnLoad

ReturnLoad helps a carrier choose freight for a planned return trip. It checks pickup and delivery order, deadlines, detour and truck capacity before comparing the benefit of consolidating shipments. The sample corridor runs from Vijayawada to Hyderabad.

## Run on Windows

Start Docker Desktop and use PowerShell at the repository root.

```powershell
docker compose up -d --build --wait
docker compose ps
```

To enable real OpenStreetMap road routing (Hyderabad–Vijayawada–Warangal–Guntur corridor):

```powershell
.\scripts\setup-osrm.ps1 -Mode corridor
$env:ROUTING_PROVIDER="osrm"; docker compose --profile osrm up -d --wait
```

For clean real-world production mode (no demo accounts, strict secret checks): copy `.env.production.example` to `.env`, set `RETURNLOAD_SECRET` and `POSTGRES_PASSWORD`, then run `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build --wait`.

Open the [dashboard](http://127.0.0.1:5173), [readiness check](http://127.0.0.1:5173/ready) or [API documentation](http://127.0.0.1:5173/docs). Use `docker compose stop` to stop services. Keep any existing .env file when upgrading.

The local-only accounts owner@returnload.local, shipper@returnload.local and admin@returnload.local share password `demo123`. These are synthetic accounts. Open **Return loads**, select a feasible shipment and choose **Plan selected route**. Use **Reports → Compare plans** to change assumptions without creating a reservation.

## Repository

| Location | Responsibility |
|---|---|
| backend/app/main.py | FastAPI, authorization, transactions, tracking, CSV import and reports |
| backend/app/fleet_optimization.py | Route generation, OR-Tools CP-SAT selection and validation |
| backend/app/routing.py | Offline simulation or OSRM distance matrix and geometry |
| backend/app/ml | Date-based evaluation, Random Forest and XGBoost |
| backend/migrations | Alembic schema upgrades |
| frontend/src | React, TypeScript, Leaflet and browser workflows |
| benchmarks and artifacts | Runner, measured comparisons, models and test evidence |
| backend/tests and frontend/e2e | Regression, process concurrency and browser tests |
| docs | Operations, project report and interview preparation |

## Results and limits

The [experiment](docs/BENCHMARK_RESULTS.md) evaluated 80 synthetic plans across 20 matched cases (`(1,3)` through `(4,12)`) with 5 timed repeats per case. Route selection averaged ₹18,794.94 of estimated additional benefit per case versus ₹17,513.40 for faster greedy selection (winning 14 cases and tying 6), turning full-trip average contribution positive (+₹469.11) on consolidated 4-truck workloads while smaller 1–3 truck averages remained negative. Five optimized cases had proven optimality and 15 used restricted searches. The historical mean beat both tree models on synthetic holdout error.

This is a local planning and teaching system. Simulated distances, browser-reported locations and cost estimates require human review. The figures do not demonstrate actual savings or predictive accuracy in a live market. Read the [audit](AUDIT_REPORT.md), [security notes](SECURITY.md) and [deployment guidance](docs/DEPLOYMENT.md) before considering real data.

## Further reading

Start with the [completion report](FINAL_REPORT.md) for the review, results, demonstration and presentation notes.

- [Quick start](QUICK_START.md) and [guided demonstration](docs/DEMO_GUIDE.md)
- [Architecture](ARCHITECTURE.md), [API](docs/API_DOCUMENTATION.md) and [algorithms](docs/ALGORITHMS.md)
- [Status](DEVELOPMENT_STATUS.md), [tests](docs/TEST_REPORT.md) and [ML evaluation](docs/ML_MODELS.md)
- [Academic report](docs/PROJECT_REPORT.md) and [108 interview questions](docs/INTERVIEW_GUIDE.md)
