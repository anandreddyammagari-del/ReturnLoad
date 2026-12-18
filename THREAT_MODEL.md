# Threat model

Protect credentials, freight offers, location history, documents, booking exclusivity, revenue and trusted model files. Boundaries separate a browser, API process, database, Redis, mounted storage and optional routing provider. The local demo assumes a trusted machine. Every demo password is public.

| Actor or failure | Data at risk | Control | Remaining exposure |
|---|---|---|---|
| Unrelated signed-in user | Trips, documents, live positions | Server-side ownership, role and active consent checks | Privileged staff are global. Add organization membership before multi-tenant use |
| Replayed request or concurrent worker | Booking capacity and refresh tokens | PostgreSQL row locks, unique active shipment, idempotency and rotating refresh records | SQLite is development only. Access tokens last up to an hour |
| Untrusted upload | Host files and model pipeline | UUID paths, bounded reads, signature checks, exact CSV schema, admin digest confirmation | Inspect content in quarantine and limit multipart bodies at the proxy |
| Malicious page or stolen token | Account actions | Explicit bearer headers, restricted origins and React text escaping | Add TLS, restrictive CSP, trusted proxy settings and stronger session management |
| External map or router | Route and location privacy | Offline planning by default and explicit OSRM configuration | Browser map tiles contact OpenStreetMap. Review service terms and location disclosure |
| Corrupt or replaced artifact | Model execution and provenance | Read-only container mount, no automatic training on imports | Joblib requires trusted artifacts. Add signed releases and isolated training |
| Provider failure or load spike | Availability and route quality | Request limits, bounded retries via manual action, provider timeout and visible simulation | Distributed quotas, job queue, circuit breaking and soak tests remain |

Incident response starts with disabling the affected service, rotating exposed secrets and revoking sessions. Preserve access-controlled audit evidence, restore to an isolated database, reconcile active bookings and verify readiness before resuming.

