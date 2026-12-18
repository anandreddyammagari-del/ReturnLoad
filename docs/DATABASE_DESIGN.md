# Database design

SQLAlchemy defines the application schema. Alembic upgrades PostgreSQL/PostGIS in Compose and can adopt earlier SQLite development databases. Revision `0002_operations` adds vehicle costs and dimensions, driver limits, trip hours, cargo restrictions, time windows, tracking consent and reservation expiry; `0003_indexes` adds composite indexes `ix_booking_trip_status` (`bookings(trip_id, status)`) and `ix_shipment_status_city` (`shipments(status, pickup_city)`); `0004_real_world` adds `organizations`, `drivers`, `invoices`, user `organization_id`/`active`/`phone`, vehicle `gross_weight_limit_tonnes`/`axle_count`, trip `driver_id`, shipment `service_minutes`, and document `sha256`. Timestamps are normalized to UTC before storage in timezone-naive columns. Latitude and longitude are numeric. The PostGIS image is present while the active planner uses application-side matrices.

## Logical relationships

```mermaid
erDiagram
  ORGANIZATIONS ||--o{ USERS : groups
  ORGANIZATIONS ||--o{ DRIVERS : employs
  USERS ||--o{ VEHICLES : owns
  USERS ||--o{ DRIVERS : registers
  USERS ||--o{ TRIPS : schedules
  DRIVERS ||--o{ TRIPS : drives
  USERS ||--o{ SHIPMENTS : publishes
  VEHICLES ||--o{ TRIPS : serves
  TRIPS ||--o{ BOOKINGS : carries
  SHIPMENTS ||--o{ BOOKINGS : history
  BOOKINGS ||--o| INVOICES : settles
  USERS ||--o{ REFRESH_SESSIONS : authenticates
  USERS ||--o{ IDEMPOTENCY_RECORDS : retries
  BOOKINGS ||--o{ IDEMPOTENCY_RECORDS : identifies
  TRIPS ||--o| TRACKING_CONSENTS : permits
  TRIPS ||--o{ TRACKING_EVENTS : observes
  USERS ||--o{ DOCUMENTS : uploads
  USERS ||--o{ NOTIFICATIONS : receives
  USERS ||--o{ AUDIT_LOGS : acts
```

IDs are UUID strings. The diagram shows logical references. The schema does not enforce all foreign keys. Add explicit foreign keys, positive-value checks, tenant boundaries and fixed-precision currency after checking existing records. Numeric estimates here should not be used as settlement entries.

## Booking lifecycle

```mermaid
stateDiagram-v2
  [*] --> requested
  requested --> expired
  requested --> cancelled
  requested --> accepted
  accepted --> cancelled
  accepted --> confirmed
  confirmed --> cancelled
  confirmed --> pickup_pending
  pickup_pending --> cancelled
  pickup_pending --> cargo_picked_up
  cargo_picked_up --> in_transit
  cargo_picked_up --> disputed
  in_transit --> delivered
  in_transit --> disputed
  delivered --> completed
  delivered --> disputed
  disputed --> completed
  completed --> [*]
  cancelled --> [*]
  expired --> [*]
```

The truck owner requests, the shipper accepts, the carrier confirms and records movement, and the shipper marks completion. Authorized staff can act across accounts. Cancellation and expiration release availability. Completion leaves a historical booking and closes the shipment. Expiry is processed lazily when reading inventory or bookings and before booking mutations. Preview inputs treat expired reservations as released without writing records.

PostgreSQL locks trip, vehicle and shipment rows and validates existing commitments before insert. A partial unique index on shipment_id excludes cancelled and expired history. An idempotency record links a user and request key to a specific booking. Reusing a key for another shipment conflicts. Status updates lock the booking. A separate refresh session row stores a unique token digest. Redis is used for throttling. SQLite is for local exploration and lacks the same row-lock semantics.

Indexes on trip vehicle/departure and location trip/time support scheduling and history lookups. Notifications, document metadata and audit records stay in the database. File contents live in private storage. Back up both. See [deployment](DEPLOYMENT.md).
