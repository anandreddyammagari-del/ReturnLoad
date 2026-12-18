# ReturnLoad API

[Interactive schema](http://127.0.0.1:8000/docs) and [OpenAPI JSON](http://127.0.0.1:8000/openapi.json) describe the current payloads. Base URL is http://127.0.0.1:8000. All paths below except health and sockets use /api/v1.

## Local walkthrough

```powershell
$api = "http://127.0.0.1:8000/api/v1"
$body = @{email="owner@returnload.local"; password="demo123"} | ConvertTo-Json
$session = Invoke-RestMethod "$api/auth/login" -Method Post -ContentType application/json -Body $body
$auth = @{Authorization="Bearer $($session.access_token)"}
$trips = Invoke-RestMethod "$api/trips" -Headers $auth
$id = $trips[0].id
Invoke-RestMethod "$api/trips/$id/recommendations" -Headers $auth
$case = @{trip_ids=@($id); fuel_price_inr=105} | ConvertTo-Json
$plans = Invoke-RestMethod "$api/optimization/what-if" -Headers $auth -Method Post -ContentType application/json -Body $case
$plans.optimized.routes
$plans.greedy.difference_to_optimized
```

This walkthrough assumes an upcoming trip. Use ISO-8601 dates with an offset. Distance is in km, payload in tonnes, volume in cubic metres, rate in INR/km and mileage in km/litre.

| Method and path | Use |
|---|---|
| GET /health and /ready | Process status and dependency checks. Readiness failure returns 503. |
| POST /auth/register, /auth/login | Create an owner or shipper account (with optional `organization_name`, `gstin`, `phone`), or obtain tokens. |
| POST /auth/refresh, /auth/logout, /auth/change-password | Supply `refresh_token` for rotation/logout; `change-password` verifies `current_password` and revokes refresh sessions. |
| GET /org/me, GET/POST /org/users, PATCH /org/users/{id} | View profile/organization; `fleet_manager` (org-scoped) and `admin` can provision or activate/deactivate users. |
| GET or POST /drivers | Register and list drivers with license numbers and `max_shift_hours` HOS limits. |
| GET or POST /vehicles, /trips, /shipments | Org-scoped for `fleet_manager`. Vehicles accept dimensions, `gross_weight_limit_tonnes`, and `axle_count`; trips accept `driver_id` (enforcing HOS shift limit); shipments accept `service_minutes` loading dwell time. |
| POST /invoices, GET /invoices, PATCH /invoices/{id}/status | Issue GST freight invoices (tolls, detention, loading, GST%, TDS%, net carrier payout) on `delivered`/`completed` bookings; shipper/admin can mark `paid` or `disputed`. |
| GET /trips/{id}/recommendations | Set optional `route_weight` and `profit_weight` in [0,1]. Their sum cannot exceed one. Returns `constraint_checks`, `estimated_revenue_inr`, `estimated_expense_inr`, `expected_contribution_inr`, `route_compatibility`, `weights_used`, `attribution`, and `reasons`. |
| POST /optimization/solve, /optimization/fleet | Supply `trip_id` or `trip_ids` (or omit `trip_ids` to plan across all upcoming accessible trips). Each truck may appear once. Inspect validation, status, route legs, `unassigned_shipment_ids`, and `unassigned_reasons`. |
| POST /optimization/what-if, /optimization/reoptimize | Four strategies share a read-only snapshot. Use available_vehicle_ids, cancelled_shipment_ids, delay_hours, deadline_hours, demand_multiplier, capacity_multiplier, fuel_price_inr, max_detour_km, operating_multiplier or seconds. Demand above one clones hypothetical loads. Never submit scenario IDs for booking. |
| POST /routing/plan | Supply trip_id and shipment_ids. Active commitments are included. Check status and warning before using the itinerary. |
| POST /bookings | Supply trip_id and shipment_id with a unique Idempotency-Key header. Reuse only for the same logical request. |
| GET /bookings and PATCH /bookings/{id}/status | Inspect scoped history and send the next status. See [transition diagram](DATABASE_DESIGN.md). |
| GET /analytics/summary, /analytics/earnings and /dashboard | Scoped application records. Costs are estimates. |
| POST /analytics/costs, /analytics/emissions, /pricing/estimate | Calculator and illustrative pricing formula. |
| GET /forecast/demand, /forecast/model-metadata and POST /forecast/predict | Inspect assumptions or submit city, model and days_ahead. Tree model target dates follow the source dataset. |
| POST /admin/history | Administrator-only CSV review and confirmation. See [data format](../DATASET_DOCUMENTATION.md). |
| POST /tracking/{trip_id}/consent | Trip owner supplies active and optionally retention_days. Revocation deletes history. |
| POST /tracking/location and GET /tracking/{trip_id} | Authorized owner sends trip_id, latitude, longitude and simulated. History is newest first. |
| GET /notifications, PATCH /notifications/{id}/read and POST /notifications/{id}/email | Read and preview one's own messages. Email previews default to no delivery. |
| GET or POST /documents, GET /documents/{id}, PATCH /documents/{id}/verification | Private multipart PDF, JPEG or PNG up to 5 MiB. Staff verification requires an administrator. |
| GET /admin/system-health, /admin/audit-logs, /admin/fraud-alerts | Operational diagnostics or rule-based flags. Review through POST /admin/fraud-alerts/{resource_id}/review. |
| GET /benchmark/strategies and /benchmark/strategies.csv | Saved synthetic experimental records, separate from live bookings. |

## WebSocket protocol

Connect to /ws/tracking/{trip_id} on the API origin. The first text frame must contain the access token alone within five seconds. Keep tokens out of URLs. The server checks access and sends `events` (each containing `stale` and `age_seconds`) and `latest` approximately every three seconds. Sending `"ping"` returns `{"type": "pong"}` and `"refresh"` pushes an immediate snapshot. Policy close code 1008 requires checking authorization or consent. Reconnect after a network failure. Use WSS behind TLS in any hosted environment.

Authentication failures return 401, forbidden actions 403, missing resources 404, booking conflicts 409, malformed inputs 422 and throttling 429.
