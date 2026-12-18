from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys, os, itertools, multiprocessing
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from app import main as api
from app.fleet_optimization import plan, replay
from app.routing import Network

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmarks"))
from run_benchmark import case


@pytest.fixture(scope="module")
def ctx():
    api.seed()
    client = TestClient(api.app)
    with api.SessionLocal() as s:

        def headers(name):
            u = s.scalar(
                api.select(api.User).where(api.User.email == name + "@returnload.local")
            )
            return {"Authorization": "Bearer " + api.issue_token(u.id, u.role)}

        a, b = headers("owner"), headers("shipper")
    return client, a, b, client.get("/api/v1/trips", headers=a).json()[0]["id"]


@pytest.mark.parametrize(
    "field,value",
    [
        ("weight_tonnes", 99),
        ("volume_m3", 99),
        ("cargo_type", "cold_chain"),
        ("compatible_vehicle_types", "flatbed"),
        ("cargo_dimensions_json", '{"width_m":8}'),
        ("deliver_by", datetime(2026, 1, 1)),
    ],
)
def test_constraints(field, value):
    f, x = case(42, 1, 1)
    setattr(x[0], field, value)
    assert not plan(f, x)["assignments"]


@pytest.mark.parametrize("seed", range(5))
def test_exhaustive(seed):
    fleet, loads = case(seed, 2, 2)
    net = Network([t for t, _, _ in fleet], loads)
    top = 0
    for choices in itertools.product([-1, 0, 1], repeat=2):
        total = 0
        for i, (t, v, _) in enumerate(fleet):
            best = None
            events = [
                (x, k) for x, c in zip(loads, choices) if c == i for k in [True, False]
            ]
            for order in itertools.permutations(events):
                try:
                    r = replay(t, v, order, net)
                except ValueError:
                    continue
                best = max(best or -1e9, r["benefit"])
            if best is None:
                break
            total += best
        else:
            top = max(top, total)
    result = plan(fleet, loads)
    assert result["contribution"] == pytest.approx(top)
    assert result["validated"]


def test_timeout_and_route_order():
    f, x = case(23, 2, 3)
    assert plan(f, x, seconds=0)["optimality"] == "unproven"
    t, v, _ = f[0]
    with pytest.raises(ValueError, match="before pickup"):
        replay(t, v, [(x[0], False)], Network([t], x))
    t.max_detour_km = 0
    assert not plan(f[:1], x)["assignments"]


def test_failed_provider(monkeypatch):
    monkeypatch.setenv("ROUTING_PROVIDER", "osrm")
    monkeypatch.delenv("OSRM_BASE_URL", raising=False)
    f, x = case(42, 1, 2)
    assert "unavailable" in plan(f, x)["warning"]


def test_tracking(ctx):
    c, a, b, t = ctx
    path = f"/api/v1/tracking/{t}/consent"
    point = dict(trip_id=t, latitude=17, longitude=78, simulated=True)
    assert c.post(path, headers=b, json={"active": True}).status_code == 403
    assert c.post(path, headers=a, json={"active": True}).is_success
    assert c.post("/api/v1/tracking/location", headers=a, json=point).is_success
    for token in ["invalid", b["Authorization"][7:]]:
        with c.websocket_connect("/ws/tracking/" + t) as ws:
            ws.send_text(token)
            with pytest.raises(WebSocketDisconnect):
                ws.receive_json()
    with c.websocket_connect("/ws/tracking/" + t) as ws:
        ws.send_text(a["Authorization"][7:])
        assert ws.receive_json()["latest"]["simulated"]
    assert c.post(path, headers=a, json={"active": False}).is_success
    assert c.get("/api/v1/tracking/" + t, headers=a).status_code == 403
    assert c.post("/api/v1/tracking/location", headers=a, json=point).status_code == 403


def test_roles_and_docs(ctx, tmp_path, monkeypatch):
    c, a, b, t = ctx
    monkeypatch.setattr(api, "ROOT", tmp_path)
    for role in ("admin", "fleet_manager"):
        assert (
            c.post(
                "/api/v1/auth/register",
                json=dict(name="Me", email="a@b.com", password="12345678", role=role),
            ).status_code
            == 403
        )
    assert (
        c.post("/api/v1/routing/plan", headers=b, json={"trip_id": t}).status_code
        == 403
    )

    def upload(data):
        return c.post(
            "/api/v1/documents",
            headers=a,
            files={"file": ("test.pdf", data, "application/pdf")},
        )

    assert upload(b"fake").status_code == 415
    path = "/api/v1/documents/" + upload(b"%PDF-1.5").json()["id"]
    assert c.get(path, headers=b).status_code == 404
    assert c.get(path, headers=a).content == b"%PDF-1.5"
    assert not c.post(
        "/api/v1/forecast/predict", json={"model": "random_forest", "city": "Hyderabad"}
    ).json()["available"]


def test_scenario_and_finances(ctx):
    c, a, b, t = ctx
    before = c.get("/api/v1/bookings", headers=a).json()
    r = c.post(
        "/api/v1/optimization/what-if",
        headers=a,
        json={"trip_ids": [t], "fuel_price_inr": 110},
    ).json()
    assert r["optimized"]["validated"]
    assert c.get("/api/v1/bookings", headers=a).json() == before
    assert (
        api.costs(
            api.CostInputs(100, 100, mileage_empty=4, loading=0, unloading=0), 200
        )["incremental_benefit"]
        == 200
    )


def create_load(c, b, w=1):
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    return c.post(
        "/api/v1/shipments",
        headers=b,
        json=dict(
            title="Race test",
            weight_tonnes=w,
            volume_m3=2,
            pickup_city="Vijayawada",
            delivery_city="Hyderabad",
            pickup_lat=16.5062,
            pickup_lon=80.648,
            delivery_lat=17.385,
            delivery_lon=78.4867,
            pickup_by=(now + timedelta(hours=36)).isoformat(),
            deliver_by=(now + timedelta(days=3)).isoformat(),
            price_inr=5000,
        ),
    ).json()["id"]


def test_expiry(ctx):
    c, a, b, t = ctx
    data = dict(trip_id=t, shipment_id=create_load(c, b))
    key = c.post("/api/v1/bookings", headers=a, json=data).json()["id"]
    with api.SessionLocal() as s:
        s.get(api.Booking, key).reservation_expires_at = datetime.now(
            timezone.utc
        ).replace(tzinfo=None) - timedelta(hours=1)
        s.commit()
    assert (
        c.patch(
            "/api/v1/bookings/" + key + "/status",
            headers=a,
            json={"status": "accepted"},
        ).status_code
        == 409
    )
    assert c.post("/api/v1/bookings", headers=a, json=data).is_success
    assert c.get("/api/v1/notifications", headers=b).json()


def worker(headers, data, barrier, q):
    api.engine.dispose(close=False)
    with TestClient(api.app) as c:
        barrier.wait(30)
        q.put(c.post("/api/v1/bookings", headers=headers, json=data).status_code)


@pytest.mark.skipif(
    not api.DATABASE_URL.startswith("postgres")
    or not api.DATABASE_URL.endswith("/rl_validation"),
    reason="isolated PostgreSQL database only",
)
@pytest.mark.parametrize("same", [True, False])
def test_process_race(ctx, same):
    c, a, b, t = ctx
    v = c.post(
        "/api/v1/vehicles",
        headers=a,
        json=dict(
            name="Concurrency", capacity_tonnes=10, capacity_m3=35, mileage_kmpl=4
        ),
    ).json()
    trip = c.get("/api/v1/trips", headers=a).json()[0]
    trip.update(vehicle_id=v["id"], max_detour_km=20)
    key = c.post("/api/v1/trips", headers=a, json=trip).json()["id"]
    ids = [create_load(c, b, 7)]
    ids.append(ids[0] if same else create_load(c, b, 7))
    mp = multiprocessing.get_context("spawn")
    barrier = mp.Barrier(2)
    q = mp.Queue()
    jobs = [
        mp.Process(
            target=worker, args=(a, dict(trip_id=key, shipment_id=i), barrier, q)
        )
        for i in ids
    ]
    for j in jobs:
        j.start()
    for j in jobs:
        j.join(60)
        assert j.exitcode == 0
    assert sorted([q.get(timeout=3), q.get(timeout=3)]) == [200, 409]


def test_import(ctx, tmp_path, monkeypatch):
    c, a, b, t = ctx
    monkeypatch.setattr(api, "ROOT", tmp_path)
    with api.SessionLocal() as s:
        u = s.scalar(api.select(api.User).where(api.User.role == "admin"))
        admin = {"Authorization": "Bearer " + api.issue_token(u.id, u.role)}
    csv = b"id,pickup_city,delivery_city,weight_tonnes,volume_m3,price_inr,created_at,cargo_type\nA,Hyd,Vij,2,3,1000,2025-02-01,food\n"

    def submit(data, headers=admin, key=""):
        return c.post(
            "/api/v1/admin/history" + key,
            headers=headers,
            files={"file": ("a.csv", data)},
        )

    assert submit(csv, a).status_code == 403
    assert submit(csv.replace(b"Hyd", b"=1")).json()["error_count"] == 1
    r = submit(csv).json()
    assert not r["accepted"]
    assert submit(csv, key="?confirm_sha256=" + r["sha256"]).json()["accepted"]


def test_misc(ctx):
    c, a, b, t = ctx
    for path in [
        "dashboard",
        "analytics/summary",
        "notifications",
        "documents",
        "benchmark/strategies",
        "benchmark/strategies.csv",
        "forecast/model-metadata",
        "locales",
        "trips/" + t + "/recommendations",
    ]:
        assert c.get("/api/v1/" + path, headers=a).is_success
    assert c.get("/ready").json()["ready"]
    assert c.post(
        "/api/v1/pricing/estimate",
        json=dict(distance_km=100, weight_tonnes=1, volume_m3=5),
    ).is_success
    assert (
        c.post(
            "/api/v1/analytics/emissions", json=dict(distance_km=100, mileage_kmpl=4)
        ).json()["estimated_co2_kg"]
        == 67
    )
    assert (
        c.post(
            "/api/v1/forecast/predict", json=dict(city="Hyderabad", model="unsupported")
        ).status_code
        == 422
    )


def test_tight_consolidated_pickups():
    from app.fleet_optimization import best

    fleet, loads = case(42, 1, 5)
    t, v, _ = fleet[0]
    for x in loads:
        x.weight_tonnes = x.volume_m3 = 1
        x.pickup_lat, x.pickup_lon = t.origin_lat, t.origin_lon
        x.pickup_by = t.departure_at
        x.deliver_by = t.departure_at + timedelta(hours=10)
    result = best(t, v, loads, Network([t], loads), limit=1)
    assert len(result["stops"]) == 10 and result["detour_km"] == 0


def test_training_dates_and_prediction(tmp_path, monkeypatch, ctx):
    from app.ml.train_forecast import train
    import json

    raw = tmp_path / "tiny.csv"
    raw.write_text(
        "created_at,pickup_city\n2026-01-01,Hyderabad\n2026-01-05,Unknown\n2026-01-05,Hyderabad\n"
    )
    folder = tmp_path / "artifacts"
    metrics = train(raw, folder)
    meta = json.loads((folder / "metadata.json").read_text())
    assert (
        meta["train_rows"] == 4
        and meta["test_rows"] == 1
        and meta["unknown_city_rows"] == 1
    )
    assert metrics["historical_average"]["mae"] == 0.75
    monkeypatch.setattr(api, "ROOT", tmp_path)
    c = ctx[0]

    def predict(city):
        return c.post(
            "/api/v1/forecast/predict", json={"model": "random_forest", "city": city}
        )

    assert predict("Unknown").status_code == 422
    assert predict("Hyderabad").json()["target_date"] == "2026-01-06"
    (folder / "demand_random_forest.joblib").write_bytes(b"corrupt")
    assert not predict("Hyderabad").json()["available"]


def test_matrix(monkeypatch):
    from app import routing

    fleet, _ = case(42, 1, 0)
    t = fleet[0][0]
    monkeypatch.setenv("ROUTING_PROVIDER", "osrm")
    monkeypatch.setattr(
        routing,
        "request",
        lambda *args: {
            "distances": [[0, 280000], [300000, 0]],
            "durations": [[0, 18000], [20000, 0]],
        },
    )
    net = Network([t], [])
    assert net.provider == "osrm"
    assert net.leg(
        (t.origin_lat, t.origin_lon), (t.destination_lat, t.destination_lon)
    ) == (280, 5)
    monkeypatch.setattr(routing, "request", lambda *args: {"distances": []})
    assert Network([t], []).provider == "simulated-road-network"


def test_lifecycle(ctx):
    c, a, b, _ = ctx
    v = c.post(
        "/api/v1/vehicles",
        headers=a,
        json=dict(name="Lifecycle", capacity_tonnes=10, capacity_m3=35, mileage_kmpl=4),
    ).json()
    trip = c.get("/api/v1/trips", headers=a).json()[0]
    trip.update(vehicle_id=v["id"])
    t = c.post("/api/v1/trips", headers=a, json=trip).json()["id"]
    load = create_load(c, b)
    key = c.post(
        "/api/v1/bookings", headers=a, json=dict(trip_id=t, shipment_id=load)
    ).json()["id"]

    def change(h, state):
        return c.patch(
            "/api/v1/bookings/" + key + "/status", headers=h, json={"status": state}
        )

    assert change(a, "accepted").status_code == 403
    assert change(b, "accepted").is_success
    for state in (
        "confirmed",
        "pickup_pending",
        "cargo_picked_up",
        "in_transit",
        "delivered",
    ):
        assert change(a, state).is_success
    assert change(b, "completed").is_success
    assert change(b, "cancelled").status_code == 409
    assert (
        c.get("/api/v1/analytics/earnings", headers=a).json()["gross_revenue_inr"]
        >= 5000
    )


def test_mail_preview_and_transport(ctx, monkeypatch):
    from app import notification_mail
    from unittest.mock import MagicMock

    c, a, b, t = ctx
    shipment = create_load(c, b)
    assert c.post(
        "/api/v1/bookings", headers=a, json={"trip_id": t, "shipment_id": shipment}
    ).is_success
    notice = c.get("/api/v1/notifications", headers=b).json()[0]
    path = "/api/v1/notifications/" + notice["id"] + "/email"
    assert c.post(path, headers=a).status_code == 404
    assert c.post(path, headers=b).json()["mode"] == "preview"
    monkeypatch.delenv("SMTP_HOST", raising=False)
    assert c.post(path + "?send=true", headers=b).status_code == 422
    transport = MagicMock()
    monkeypatch.setattr(notification_mail.smtplib, "SMTP_SSL", transport)
    for k, v in dict(
        SMTP_HOST="test.invalid",
        SMTP_USERNAME="test",
        SMTP_PASSWORD="placeholder",
        SMTP_FROM="test@example.invalid",
        SMTP_RECIPIENTS="enrolled@example.invalid",
    ).items():
        monkeypatch.setenv(k, v)
    with pytest.raises(ValueError):
        notification_mail.deliver("other@example.invalid", "Title", "Body", True)
    assert notification_mail.deliver("enrolled@example.invalid", "Title", "Body", True)[
        "sent"
    ]
    transport.return_value.__enter__.return_value.send_message.assert_called_once()


def test_offline_vehicle_keeps_unserved_work_visible(ctx):
    c, a, b, t = ctx
    old = c.get("/api/v1/bookings", headers=a).json()
    fixed = [r for r in old if r["trip_id"] == t and r["status"] == "requested"]
    if not fixed:
        key = create_load(c, b)
        assert c.post(
            "/api/v1/bookings", headers=a, json={"trip_id": t, "shipment_id": key}
        ).is_success
    else:
        key = fixed[0]["shipment_id"]
    payload = {"trip_ids": [t], "available_vehicle_ids": []}
    r = c.post("/api/v1/optimization/reoptimize", headers=a, json=payload).json()
    assert key in r["optimized"]["requires_reassignment"]
    assert key in r["optimized"]["unassigned_shipment_ids"]
    assert r["optimized"]["routes"] == []
    payload["cancelled_shipment_ids"] = [key]
    preview = c.post("/api/v1/optimization/reoptimize", headers=a, json=payload).json()
    assert key not in preview["optimized"]["unassigned_shipment_ids"]
    assert any(
        r["shipment_id"] == key and r["status"] == "requested"
        for r in c.get("/api/v1/bookings", headers=a).json()
    )


def test_authorized_shipper_disconnects_on_revoke(ctx):
    c, a, b, _ = ctx
    v = c.post(
        "/api/v1/vehicles",
        headers=a,
        json=dict(
            name="Consent test", capacity_tonnes=3, capacity_m3=8, mileage_kmpl=4
        ),
    ).json()
    trip = c.get("/api/v1/trips", headers=a).json()[0]
    trip.update(vehicle_id=v["id"])
    t = c.post("/api/v1/trips", headers=a, json=trip).json()["id"]
    job = c.post(
        "/api/v1/bookings",
        headers=a,
        json=dict(trip_id=t, shipment_id=create_load(c, b)),
    ).json()
    status = "/api/v1/bookings/" + job["id"] + "/status"
    path = "/api/v1/tracking/" + t
    assert c.post(path + "/consent", headers=a, json={"active": True}).is_success
    assert c.patch(status, headers=b, json={"status": "accepted"}).is_success
    assert c.get(path, headers=b).status_code == 403
    assert c.patch(status, headers=a, json={"status": "confirmed"}).is_success
    assert c.get(path, headers=b).is_success
    with c.websocket_connect("/ws/tracking/" + t) as ws:
        ws.send_text(b["Authorization"][7:])
        assert ws.receive_json()["events"] == []
        assert c.post(path + "/consent", headers=a, json={"active": False}).is_success
        with pytest.raises(WebSocketDisconnect):
            ws.receive_json()


def test_driver_window_and_capacity_reuse():
    from app.fleet_optimization import best

    f, x = case(7, 1, 2)
    t, v, _ = f[0]
    x[0].pickup_lat, x[0].pickup_lon = t.origin_lat, t.origin_lon
    x[0].delivery_lat, x[0].delivery_lon = 17.14, 79.62
    x[1].pickup_lat, x[1].pickup_lon = 17.14, 79.62
    for item in x:
        item.weight_tonnes = v.capacity_tonnes
        item.pickup_by = t.departure_at + timedelta(hours=8)
        item.deliver_by = t.departure_at + timedelta(hours=11)
    x[0].pickup_from = t.departure_at + timedelta(hours=1)
    net = Network([t], x)
    route = best(t, v, x, net)
    assert [stop["occupancy_tonnes"] for stop in route["stops"]] == [6, 0, 6, 0]
    assert route["duration_hours"] >= 1 + route["distance_km"] / 45 - 1e-6
    v.driver_available_until = t.departure_at + timedelta(hours=2)
    with pytest.raises(ValueError):
        best(t, v, x, net)


def test_readiness_and_session_guards(ctx, monkeypatch):
    from app import security

    c, a, b, t = ctx
    expired = security.issue_token("some-id", "shipper", -1)
    assert (
        c.get(
            "/api/v1/trips", headers={"Authorization": "Bearer " + expired}
        ).status_code
        == 401
    )
    with pytest.raises(ValueError):
        security.decode_token(expired)
    assert not security.verify_password("sample", "sample")
    monkeypatch.setattr(security, "pwd_context", None)
    encoded = security.hash_password("sample")
    assert security.verify_password("sample", encoded)
    assert not security.verify_password("bad", encoded)
    monkeypatch.setattr(api, "ENABLE_DEMO_DATA", False)
    assert c.get("/api/v1/trips", headers=a).status_code == 401
    assert (
        c.post(
            "/api/v1/auth/login",
            json={"email": "admin@returnload.local", "password": "demo123"},
        ).status_code
        == 403
    )


@pytest.mark.parametrize("limit", [0, 18])
def test_additive_compatibility_api(limit):
    from app.optimization import Candidate, optimize

    rows = [
        Candidate("a", 2, 1, 500, 6, 1),
        Candidate("b", 3, 2, 400, 8, 1),
        Candidate("c", 1, 2, -100, 1, 1),
    ]
    result = optimize(rows, 10, 20, 10, limit)
    assert result["shipment_ids"] == ["a"] and result["contribution"] == 500
    with pytest.raises(ValueError):
        optimize([rows[0], rows[0]], 10, 20, 10)


def test_corrupt_metadata_does_not_block_dashboard(ctx, monkeypatch, tmp_path):
    monkeypatch.setattr(api, "ROOT", tmp_path)
    folder = tmp_path / "artifacts"
    folder.mkdir()
    (folder / "metadata.json").write_text("not-json")
    assert ctx[0].get("/api/v1/forecast/model-metadata").json()["available"] is False


def test_corridor_filtering_and_routing_health(monkeypatch):
    from app import routing

    f, loads = case(42, 1, 2)
    t = f[0][0]
    far = api.SimpleNamespace(**vars(loads[0]))
    far.id = "far-chennai"
    far.pickup_lat, far.pickup_lon = 13.0827, 80.2707
    far.delivery_lat, far.delivery_lon = 12.9716, 77.5946
    kept, pruned = routing.filter_corridor_loads([t], [loads[0], far])
    assert loads[0] in kept and far in pruned

    monkeypatch.setenv("ROUTING_PROVIDER", "simulated")
    health = routing.health_check()
    assert health["healthy"] and not health["truck_restrictions_verified"]

    monkeypatch.setenv("ROUTING_PROVIDER", "osrm")
    monkeypatch.setattr(routing, "request", lambda *args: {"routes": [{}]})
    osrm_ok = routing.health_check()
    assert osrm_ok["active_provider"] == "osrm" and osrm_ok["healthy"]

    monkeypatch.setattr(
        routing, "request", lambda *args: (_ for _ in ()).throw(OSError("down"))
    )
    osrm_down = routing.health_check()
    assert osrm_down["fallback_active"] and not osrm_down["healthy"]


def test_explainable_recommendations_and_weights(ctx):
    c, a, b, t = ctx
    # Create an infeasible load with multiple failing constraints (cold_chain + overweight + far)
    now = datetime.now(timezone.utc)
    bad = c.post(
        "/api/v1/shipments",
        headers=b,
        json=dict(
            title="Impossible multi-fail",
            cargo_type="cold_chain",
            weight_tonnes=45,
            volume_m3=99,
            pickup_city="Chennai",
            delivery_city="Bengaluru",
            pickup_lat=13.0827,
            pickup_lon=80.2707,
            delivery_lat=12.9716,
            delivery_lon=77.5946,
            pickup_by=(now + timedelta(hours=24)).isoformat(),
            deliver_by=(now + timedelta(hours=48)).isoformat(),
            price_inr=50000,
        ),
    ).json()
    recs = c.get(
        f"/api/v1/trips/{t}/recommendations?route_weight=0.7&profit_weight=0.2",
        headers=a,
    ).json()
    bad_rec = next(r for r in recs if r["shipment"]["id"] == bad["id"])
    assert not bad_rec["feasible"] and bad_rec["score"] == 0.0
    assert not bad_rec["constraint_checks"]["weight"]
    assert not bad_rec["constraint_checks"]["volume"]
    assert not bad_rec["constraint_checks"]["cargo_type"]
    assert len(bad_rec["reasons"]) >= 3
    assert c.get(
        f"/api/v1/trips/{t}/recommendations?route_weight=0.7&profit_weight=0.5",
        headers=a,
    ).status_code == 422


def test_unassigned_reasons_and_ws_ping(ctx):
    c, a, b, t = ctx
    f, x = case(7, 1, 2)
    x[1].cargo_type = "cold_chain"
    res = plan(f, x)
    assert x[1].id in res["unassigned_reasons"]
    assert "refrigeration" in res["unassigned_reasons"][x[1].id].lower()

    assert c.post(
        f"/api/v1/tracking/{t}/consent", headers=a, json={"active": True}
    ).is_success
    with c.websocket_connect("/ws/tracking/" + t) as ws:
        ws.send_text(a["Authorization"][7:])
        first = ws.receive_json()
        assert "events" in first
        ws.send_text("ping")
        assert ws.receive_json() == {"type": "pong"}
    assert c.post(
        f"/api/v1/tracking/{t}/consent", headers=a, json={"active": False}
    ).is_success


def test_stop_service_minutes_and_driver_shift():
    f, x = case(7, 1, 1)
    t, v, _ = f[0]
    x[0].deliver_by = t.departure_at + timedelta(hours=10)
    x[0].service_minutes = 30
    net = Network([t], x)
    r = replay(t, v, [(x[0], True), (x[0], False)], net)
    assert r["stops"][0]["service_minutes"] == 30
    assert r["duration_hours"] >= 6.5

    x[0].service_minutes = 700
    with pytest.raises(ValueError, match="Driver hours exceeded|Delivery deadline missed"):
        replay(t, v, [(x[0], True), (x[0], False)], net)


def test_multi_tenant_org_drivers_invoices_and_password(ctx):
    c, _, _, _ = ctx

    def reg(name, email, role, org_name=None):
        payload = dict(name=name, email=email, password="Password123!", role=role)
        if org_name:
            payload["organization_name"] = org_name
        return c.post("/api/v1/auth/register", json=payload).json()

    org_a_owner = reg("Alpha Owner", f"alpha-{datetime.now().timestamp()}@example.com", "truck_owner", "Alpha Logistics")
    org_b_owner = reg("Beta Owner", f"beta-{datetime.now().timestamp()}@example.com", "truck_owner", "Beta Logistics")
    shipper = reg("Gamma Shipper", f"gamma-{datetime.now().timestamp()}@example.com", "shipper", "Gamma Foods")

    with api.SessionLocal() as s:
        u_a = s.get(api.User, org_a_owner["id"])
        mgr_a = api.User(
            name="Alpha Fleet Mgr",
            email=f"mgr-{datetime.now().timestamp()}@example.com",
            password=api.hash_password("Password123!"),
            role="fleet_manager",
            organization_id=u_a.organization_id,
        )
        s.add(mgr_a)
        s.commit()
        mgr_a_headers = {"Authorization": "Bearer " + api.issue_token(mgr_a.id, mgr_a.role)}

    a_hdr = {"Authorization": "Bearer " + org_a_owner["token"]}
    b_hdr = {"Authorization": "Bearer " + org_b_owner["token"]}
    s_hdr = {"Authorization": "Bearer " + shipper["token"]}

    # Org A fleet manager can create users in Org A (not admin), cannot see Org B
    assert c.post("/api/v1/org/users", headers=mgr_a_headers, json=dict(
        name="Bad Admin", email="badadmin@example.com", password="Password123!", role="admin"
    )).status_code == 403
    staff = c.post("/api/v1/org/users", headers=mgr_a_headers, json=dict(
        name="Alpha Driver User", email=f"staff-{datetime.now().timestamp()}@example.com", password="Password123!", role="truck_owner"
    ))
    assert staff.status_code == 201
    assert c.patch(f"/api/v1/org/users/{org_b_owner['id']}", headers=mgr_a_headers, json={"active": False}).status_code == 404

    # Register driver and cap trip shift hours
    drv = c.post("/api/v1/drivers", headers=a_hdr, json=dict(
        name="Ramesh", license_number="AP16-2020-991", max_shift_hours=9
    ))
    assert drv.status_code == 201
    va = c.post("/api/v1/vehicles", headers=a_hdr, json=dict(
        name="Alpha-01", capacity_tonnes=10, capacity_m3=30, mileage_kmpl=4, gross_weight_limit_tonnes=16.2, axle_count=2
    )).json()
    vb = c.post("/api/v1/vehicles", headers=b_hdr, json=dict(
        name="Beta-01", capacity_tonnes=10, capacity_m3=30, mileage_kmpl=4
    )).json()
    now = datetime.now(timezone.utc)
    ta = c.post("/api/v1/trips", headers=a_hdr, json=dict(
        vehicle_id=va["id"], driver_id=drv.json()["id"],
        origin="Vijayawada", destination="Hyderabad",
        origin_lat=16.5062, origin_lon=80.648, destination_lat=17.385, destination_lon=78.4867,
        departure_at=(now + timedelta(days=1)).isoformat(), max_detour_km=100, max_route_hours=18
    )).json()
    assert ta["max_route_hours"] == 9
    tb = c.post("/api/v1/trips", headers=b_hdr, json=dict(
        vehicle_id=vb["id"], origin="Vijayawada", destination="Hyderabad",
        origin_lat=16.5062, origin_lon=80.648, destination_lat=17.385, destination_lon=78.4867,
        departure_at=(now + timedelta(days=1)).isoformat(), max_detour_km=100
    )).json()

    # Org A fleet_manager sees Trip A, blocked from Trip B
    mgr_trips = [row["id"] for row in c.get("/api/v1/trips", headers=mgr_a_headers).json()]
    assert ta["id"] in mgr_trips and tb["id"] not in mgr_trips
    assert c.post("/api/v1/optimization/solve", headers=mgr_a_headers, json={"trip_id": tb["id"]}).status_code == 403

    # End-to-end GST invoice generation and settlement
    sh_id = create_load(c, s_hdr)
    bk = c.post("/api/v1/bookings", headers=a_hdr, json=dict(trip_id=ta["id"], shipment_id=sh_id)).json()
    c.patch(f"/api/v1/bookings/{bk['id']}/status", headers=s_hdr, json={"status": "accepted"})
    for st in ("confirmed", "pickup_pending", "cargo_picked_up", "in_transit", "delivered"):
        c.patch(f"/api/v1/bookings/{bk['id']}/status", headers=a_hdr, json={"status": st})
    inv = c.post("/api/v1/invoices", headers=a_hdr, json=dict(
        booking_id=bk["id"], tolls_inr=400, detention_inr=0, loading_inr=500, gst_rate_pct=5, tds_rate_pct=1
    ))
    assert inv.status_code == 201
    inv_data = inv.json()
    assert inv_data["gst_inr"] == 295.0 and inv_data["total_payable_inr"] == 6195.0
    assert c.post("/api/v1/invoices", headers=a_hdr, json=dict(booking_id=bk["id"])).status_code == 409
    assert c.patch(f"/api/v1/invoices/{inv_data['id']}/status", headers=a_hdr, json={"status": "paid"}).status_code == 403
    assert c.patch(f"/api/v1/invoices/{inv_data['id']}/status", headers=s_hdr, json={"status": "paid"}).json()["status"] == "paid"

    # Password change revokes old refresh token
    assert c.post("/api/v1/auth/change-password", headers=a_hdr, json=dict(
        current_password="Password123!", new_password="NewPassword456!"
    )).status_code == 200
    assert c.post("/api/v1/auth/refresh", json={"refresh_token": org_a_owner["refresh_token"]}).status_code == 401


