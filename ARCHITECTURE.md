# ReturnLoad architecture

A modular monolith keeps the deployment small. One FastAPI service owns data mutations, served behind an Nginx edge proxy (`/api/`, `/ws/`, `/ready`, `/health` on port 80 / `127.0.0.1:5173`) with Content-Security-Policy and 6 MB request-body bounds. Pure planning and financial functions accept the data they need and can run in tests without a live server. ML serves estimates independently. Authentication, multi-tenant organization scoping (`Organization`), role access, and row-level booking/invoice locking remain on the server.

```mermaid
flowchart LR
  UI[React and Leaflet] -->|Same-origin REST/WS| Edge[Nginx Edge Proxy]
  Edge --> API[FastAPI + Background Worker]
  API --> Auth[Roles, Orgs & Sessions]
  Auth --> PG[(SQLAlchemy and PostgreSQL)]
  Auth --> R[(Optional Redis throttling)]
  API --> Plan[Recommendations and route selection]
  Plan --> Matrix[Simulated or OSRM matrix]
  Plan --> Solver[OR-Tools CP-SAT]
  API --> Ledger[GST Invoices & Documents]
  API --> Forecast[Trusted forecast bundle]
  API --> Private[Private storage]
  API --> PG
```

## Request data flow

```mermaid
flowchart TD
  Carrier --> Trip[Trip, vehicle, driver & shift limit]
  Shipper --> Load[Shipment, deadlines & service min]
  Trip --> Preview[Read-only planning inputs]
  Load --> Preview
  Preview --> Results[Feasibility, order and costs]
  Results --> Decision{Request booking?}
  Decision -->|No| Preview
  Decision -->|Yes| Locks[Lock trip, truck and shipment]
  Locks --> Check{Still feasible?}
  Check -->|No| Conflict[Return conflict and refresh]
  Check -->|Yes| Tx[Commit booking, notification and audit]
  Tx --> Timeline[Shipper and carrier actions]
  Timeline --> Reports[Completed earnings & GST Invoices]
```

PostgreSQL is authoritative for reservations, organizations, drivers, and GST settlement invoices. A background lifespan worker periodically expires overdue reservations and prunes expired tracking events (`MAINTENANCE_INTERVAL_SECONDS`). Redis failure can degrade throttling and readiness; it cannot authorize a duplicate shipment. SQLite supports laptop development. WebSocket snapshots read shared records, so clients can reconnect to different workers. Push fan-out and malware scanning remain future work.

See [database design](docs/DATABASE_DESIGN.md), [optimization](docs/ALGORITHMS.md), [learning](docs/ML_MODELS.md), [deployment](docs/DEPLOYMENT.md) and [threat model](THREAT_MODEL.md).
