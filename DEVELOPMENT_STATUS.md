# ReturnLoad development status

**18 December 2026 · Final completion, audit, and verification**

The four-service Compose application is available at [the dashboard](http://127.0.0.1:5173). Use the [quick start](QUICK_START.md) after restarting the laptop. For the project handoff, see the [completion report](FINAL_REPORT.md).

## Milestone record

| Phase | Delivered | Evidence and boundaries |
|---|---|---|
| 1. Review | Traced placeholder totals, schema drift, role checks, read-loop locking, empty-fleet edge case, missing UI controls, and mobile layout | [Audit register](AUDIT_REPORT.md) includes all findings and open boundaries |
| 2. Persistence | Added migrations `0002_operations`, `0003_indexes`, and `0004_real_world` (`organizations`, `drivers`, `invoices`, `service_minutes`, `sha256`), active uniqueness, expiry, row locks and idempotency | Empty and populated databases upgraded. Two PostgreSQL races returned one success and one conflict each |
| 3. Planning | Replaced independent shipment selection with candidate routes, CP-SAT selection, stop checks, stop loading/unloading `service_minutes`, driver HOS shift bounds, corridor filtering, `diagnose_compatibility`, and `unassigned_reasons` | Five small cases matched exhaustive search. Search caps and ordinary driving profile limits are documented in [Algorithms](docs/ALGORITHMS.md) |
| 4. Workflows | Added consent-based location sharing with Leaflet trail map, continuous GPS `watchPosition` mode, WebSocket `ping`/`refresh`, shipper access, revocation, email previews, Recharts scenario comparisons, documents vault, GST invoice settlement ledger, and CSV/PDF exports | Chromium verified a role handoff from posting to completed delivery, GST invoice issue & mark paid, simulated tracking, CSV and print output |
| 5. Data and ML | Seeded corridor examples, added admin CSV SHA-256 validation UI, interactive demand predictor UI, and trained dated daily models | [Evaluation](docs/ML_MODELS.md) shows the training mean beat both tree models |
| 6. Application hardening | Restricted registration, added `Organization` scoping for `fleet_manager`, password change + staff provisioning UI, Nginx edge reverse proxy (`client_max_body_size 6m`, CSP), background expiry/retention worker, and `docker-compose.prod.yml` | [Security review](SECURITY.md) and [threat model](THREAT_MODEL.md). `npm audit` clean (0 vulnerabilities); Python runtime-linux.lock audited previously |
| 7. Interface | Restored mobile navigation, added scoring weight sliders, cargo/status filters, pagination, fleet optimization trigger, pricing estimator, Account/Org panel, Driver compliance panel, and `en`/`te`/`hi` localization | Three role views, English, Telugu and Hindi labels, 390 px and 1440 px Chromium views verified. Some secondary form hints remain English |
| 8. Experiments | Generated 80 benchmark rows across 20 matched workloads (`(1,3)..(4,12)`) with 5 timed repeats per case (400 timed planning runs) | [Saved results](docs/BENCHMARK_RESULTS.md). Five proven optimal solutions and 15 restricted optimized plans |
| 9. Delivery | Built frontend and backend images, checked migrations (`0004_real_world`), Nginx edge `/ready` proxy with dynamic DNS re-resolution (`resolver 127.0.0.11`), startup, health, model availability, live OSRM Compose profile (`scripts/setup-osrm.ps1` building Southern India corridor graph -> `returnload-osrm-1` healthy, Vijayawada–Hyderabad `274.91 km` / `4,122` road coordinates), and database restore | Core services (`db`, `redis`, `backend`, `frontend`) + optional `osrm` service verified healthy (`routing_health.active_provider="osrm"`). CI has local equivalents; remote GitHub runner unverified |
| 10. Handoff | Updated operations, API, academic report, diagrams, demo and 108-question interview material | [Project report](docs/PROJECT_REPORT.md) and [108 questions](docs/INTERVIEW_GUIDE.md) |

## Final local checks

| Suite | Result |
|---|---|
| PostgreSQL pytest | 48 passed, 84.43% backend statement coverage (1,708 / 2,023) |
| SQLite pytest | 46 passed, two PostgreSQL-only skips |
| Vitest / Playwright | 6 passed (Vitest) / 5 passed (Playwright Chromium) |
| Vite production build / Compose builds | Passed |

[Evidence and reproduction instructions](docs/TEST_REPORT.md) include test limitations. Re-run the isolated tests after changing code.

## Operational boundaries

- Planning is advisory. Assignment and timing are bounded, single-trip-per-truck decisions. Commercial settlement requires GST invoices issued and confirmed outside external payment gateways.
- Simulation is the default until `ROUTING_PROVIDER=osrm` is enabled with a populated OSRM graph (`scripts/setup-osrm.ps1`). Even with OSRM car routing, truck height, bridge weight, and axle limits require a truck-aware routing profile. Physical GPS hardware, live SMTP credentials, and SMS are external dependencies.
- Before public internet exposure, place a TLS terminator in front of port 80, add centralized distributed rate limits, protected off-host backups, malware scanning on uploads, and run load/accessibility tests. See [deployment and recovery](docs/DEPLOYMENT.md).
- Preserve the local .env and private storage. The existing PostgreSQL volume is reused. A fresh machine uses its own named volume. A PostgreSQL dump and SQLite snapshot are stored privately under storage/backups.
