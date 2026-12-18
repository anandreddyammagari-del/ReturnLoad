from fastapi.testclient import TestClient
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from app.main import app, haversine, seed

client = TestClient(app)


def test_health():
    assert client.get("/health").status_code == 200


def test_distance():
    assert 240 < haversine(16.5062, 80.648, 17.385, 78.4867) < 260


def test_demo_login():
    seed()
    r = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@returnload.local", "password": "demo123"},
    )
    assert r.status_code == 200 and r.json()["role"] == "truck_owner"
    assert "." in r.json()["token"]


def test_authenticated_optimization_and_costs():
    seed()
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@returnload.local", "password": "demo123"},
    ).json()
    headers = {"Authorization": "Bearer " + login["token"]}
    trip = client.get("/api/v1/trips", headers=headers).json()[0]
    r = client.post(
        "/api/v1/optimization/solve", json={"trip_id": trip["id"]}, headers=headers
    )
    assert r.status_code == 200 and r.json()["status"] in (
        "optimal",
        "feasible_restricted",
        "feasible_time_limited",
        "best_found_greedy",
        "infeasible",
    )
    assert r.json()["validated"] and (
        r.json()["status"] == "optimal" or r.json()["optimality"] == "unproven"
    )
    fleet = client.post(
        "/api/v1/optimization/fleet", json={"trip_ids": [trip["id"]]}, headers=headers
    )
    assert fleet.status_code == 200 and "assignments" in fleet.json()
    c = client.post(
        "/api/v1/analytics/costs",
        json={"distance_km": 250, "empty_distance_km": 250, "revenue": 16000},
    )
    assert c.status_code == 200 and c.json()["contribution"] < 16000
    earnings = client.get("/api/v1/analytics/earnings", headers=headers)
    assert (
        earnings.status_code == 200
        and earnings.json()["data_type"] == "application_records"
    )


def test_route_plan_and_transition_protection():
    seed()
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@returnload.local", "password": "demo123"},
    ).json()
    headers = {"Authorization": "Bearer " + login["token"]}
    trip = client.get("/api/v1/trips", headers=headers).json()[0]
    plan = client.post(
        "/api/v1/routing/plan",
        json={"trip_id": trip["id"], "shipment_ids": []},
        headers=headers,
    )
    assert (
        plan.status_code == 200 and plan.json()["truck_restrictions_verified"] is False
    )
    available = client.get("/api/v1/shipments", headers=headers).json()
    selected = [x["id"] for x in available[:2]]
    detailed = client.post(
        "/api/v1/routing/plan",
        json={"trip_id": trip["id"], "shipment_ids": selected},
        headers=headers,
    )
    assert detailed.status_code == 200 and detailed.json()["provider"] in (
        "ortools-routing",
        "simulated-road-network",
    )
    assert (
        client.patch(
            "/api/v1/bookings/not-found/status",
            json={"status": "accepted"},
            headers=headers,
        ).status_code
        == 404
    )


def test_refresh_rotation_and_authorization():
    seed()
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@returnload.local", "password": "demo123"},
    ).json()
    assert login.get("refresh_token") and login.get("access_token")
    assert client.get("/api/v1/trips").status_code == 401
    rotated = client.post(
        "/api/v1/auth/refresh", json={"refresh_token": login["refresh_token"]}
    )
    assert rotated.status_code == 200 and rotated.json().get("refresh_token")
    assert (
        client.post(
            "/api/v1/auth/refresh", json={"refresh_token": login["refresh_token"]}
        ).status_code
        == 401
    )


def test_booking_idempotency_and_cancel():
    seed()
    shipper = client.post(
        "/api/v1/auth/login",
        json={"email": "shipper@returnload.local", "password": "demo123"},
    ).json()
    owner = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@returnload.local", "password": "demo123"},
    ).json()
    owner_headers = {"Authorization": "Bearer " + owner["token"]}
    new_shipment = client.post(
        "/api/v1/shipments",
        headers={"Authorization": "Bearer " + shipper["token"]},
        json={
            "title": "Idempotency test load",
            "cargo_type": "general",
            "weight_tonnes": 1,
            "volume_m3": 2,
            "pickup_city": "Vijayawada",
            "delivery_city": "Hyderabad",
            "pickup_lat": 16.5062,
            "pickup_lon": 80.648,
            "delivery_lat": 17.385,
            "delivery_lon": 78.4867,
            "pickup_by": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat(),
            "deliver_by": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat(),
            "price_inr": 2500,
        },
    ).json()
    trip = client.get("/api/v1/trips", headers=owner_headers).json()[0]
    request_key = "test-idempotency-" + str(uuid4())
    first = client.post(
        "/api/v1/bookings",
        headers={**owner_headers, "Idempotency-Key": request_key},
        json={"trip_id": trip["id"], "shipment_id": new_shipment["id"]},
    )
    second = client.post(
        "/api/v1/bookings",
        headers={**owner_headers, "Idempotency-Key": request_key},
        json={"trip_id": trip["id"], "shipment_id": new_shipment["id"]},
    )
    assert (
        first.status_code == 200
        and second.status_code == 200
        and first.json()["id"] == second.json()["id"]
    )
    cancelled = client.patch(
        "/api/v1/bookings/" + first.json()["id"] + "/status",
        headers=owner_headers,
        json={"status": "cancelled"},
    )
    assert cancelled.status_code == 200
