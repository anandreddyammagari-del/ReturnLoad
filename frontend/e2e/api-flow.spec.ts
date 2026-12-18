import { test, expect } from "@playwright/test";
test.use({ baseURL: process.env.E2E_API_URL || "http://127.0.0.1:8000" });
test("health, login and recommendation workflow", async ({ request }) => {
  test.skip(
    !process.env.E2E_DISPOSABLE,
    "Run the booking flow on disposable data",
  );
  const health = await request.get("/health");
  expect(health.ok()).toBeTruthy();
  const login = await request.post("/api/v1/auth/login", {
    data: { email: "owner@returnload.local", password: "demo123" },
  });
  expect(login.ok()).toBeTruthy();
  const owner = await login.json();
  const auth = { Authorization: `Bearer ${owner.token}` };
  const trips = await request.get("/api/v1/trips", { headers: auth });
  expect(trips.ok()).toBeTruthy();
  const rows = await trips.json();
  expect(rows.length).toBeGreaterThan(0);
  const recs = await request.get(
    `/api/v1/trips/${rows[0].id}/recommendations`,
    { headers: auth },
  );
  expect(recs.ok()).toBeTruthy();
  expect(Array.isArray(await recs.json())).toBeTruthy();
  const shipperLogin = await request.post("/api/v1/auth/login", {
    data: { email: "shipper@returnload.local", password: "demo123" },
  });
  expect(shipperLogin.ok()).toBeTruthy();
  const shipper = await shipperLogin.json();
  const stamp = Date.now();
  const shipment = await request.post("/api/v1/shipments", {
    headers: { Authorization: `Bearer ${shipper.token}` },
    data: {
      title: `E2E load ${stamp}`,
      cargo_type: "general",
      weight_tonnes: 1,
      volume_m3: 2,
      pickup_city: "Vijayawada",
      delivery_city: "Hyderabad",
      pickup_lat: 16.5062,
      pickup_lon: 80.648,
      delivery_lat: 17.385,
      delivery_lon: 78.4867,
      pickup_by: new Date(Date.now() + 2 * 86400000).toISOString(),
      deliver_by: new Date(Date.now() + 3 * 86400000).toISOString(),
      price_inr: 2500,
    },
  });
  expect(shipment.ok()).toBeTruthy();
  const shipmentRow = await shipment.json();
  const route = await request.post("/api/v1/routing/plan", {
    headers: auth,
    data: { trip_id: rows[0].id, shipment_ids: [shipmentRow.id] },
  });
  expect(route.ok()).toBeTruthy();
  const booking = await request.post("/api/v1/bookings", {
    headers: { ...auth, "Idempotency-Key": `e2e-${stamp}` },
    data: { trip_id: rows[0].id, shipment_id: shipmentRow.id },
  });
  expect(booking.ok()).toBeTruthy();
  const bookingRow = await booking.json();
  const accepted = await request.patch(
    `/api/v1/bookings/${bookingRow.id}/status`,
    {
      headers: { Authorization: `Bearer ${shipper.token}` },
      data: { status: "accepted" },
    },
  );
  expect(accepted.ok()).toBeTruthy();
  const consent = await request.post(`/api/v1/tracking/${rows[0].id}/consent`, {
    headers: auth,
    data: { active: true },
  });
  expect(consent.ok()).toBeTruthy();
  const location = await request.post("/api/v1/tracking/location", {
    headers: auth,
    data: {
      trip_id: rows[0].id,
      latitude: 17.38,
      longitude: 78.48,
      simulated: true,
    },
  });
  expect(location.ok()).toBeTruthy();
  const earnings = await request.get("/api/v1/analytics/earnings", {
    headers: auth,
  });
  expect(earnings.ok()).toBeTruthy();
});
