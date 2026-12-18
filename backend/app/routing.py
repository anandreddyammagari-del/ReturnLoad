"""One coherent distance, duration, corridor-filtering, and attribution model."""

from functools import lru_cache
from math import radians, cos, sin, atan2, sqrt, isfinite
from urllib.request import urlopen
import os, json, time


SIMULATED_ATTRIBUTION = (
    "Map tiles © OpenStreetMap contributors; simulated road distances "
    "(1.18 × Haversine at 45 km/h; heavy-truck restrictions unverified)."
)
OSRM_ATTRIBUTION = (
    "Map tiles © OpenStreetMap contributors; routing via OSRM driving profile "
    "(car profile; bridge, axle-weight, height, and truck restrictions unverified)."
)
TRUCK_LIMITATIONS_NOTE = (
    "Car/simulated routing does not verify bridge weight limits, vertical clearance, "
    "axle loads, or commercial truck access restrictions; use a certified truck-routing provider before dispatch."
)


def haversine(a_lat, a_lon, b_lat, b_lon):
    h = (
        sin(radians(b_lat - a_lat) / 2) ** 2
        + cos(radians(a_lat))
        * cos(radians(b_lat))
        * sin(radians(b_lon - a_lon) / 2) ** 2
    )
    return 12742 * atan2(sqrt(h), sqrt(max(0, 1 - h)))


def corridor_detour_estimate(trip, shipment):
    """Return estimated corridor detour in km (1.18x Haversine lower bound)."""
    direct = haversine(
        trip.origin_lat, trip.origin_lon, trip.destination_lat, trip.destination_lon
    )
    via_load = (
        haversine(
            trip.origin_lat, trip.origin_lon, shipment.pickup_lat, shipment.pickup_lon
        )
        + haversine(
            shipment.pickup_lat,
            shipment.pickup_lon,
            shipment.delivery_lat,
            shipment.delivery_lon,
        )
        + haversine(
            shipment.delivery_lat,
            shipment.delivery_lon,
            trip.destination_lat,
            trip.destination_lon,
        )
    )
    return max(0.0, (via_load - direct) * 1.18)


def within_corridor(trip, shipment, margin_factor=1.5, margin_km=40.0):
    """Check whether a shipment is plausibly within the trip's detour corridor."""
    # Allow a safety buffer so winding road paths are not falsely pruned before OSRM checks.
    bound = max(trip.max_detour_km * margin_factor + margin_km, trip.max_detour_km + 50.0)
    return corridor_detour_estimate(trip, shipment) <= bound


def filter_corridor_loads(trips, loads):
    """Split loads into corridor-eligible candidates and pruned out-of-corridor loads."""
    if not trips:
        return [], list(loads)
    kept, pruned = [], []
    for load in loads:
        if any(within_corridor(trip, load) for trip in trips):
            kept.append(load)
        else:
            pruned.append(load)
    return kept, pruned


@lru_cache(maxsize=32)
def _fetch(url, bucket):
    with urlopen(url, timeout=3) as response:
        payload = json.loads(response.read(8000000))
    if payload.get("code") != "Ok":
        raise ValueError("Routing failed")
    return payload


def request(kind, points, options):
    base = os.environ["OSRM_BASE_URL"].rstrip("/")
    coords = ";".join(f"{lon},{lat}" for lat, lon in points)
    return _fetch(
        f"{base}/{kind}/v1/driving/{coords}?{options}", int(time.time() / 300)
    )


def geometry(points):
    if os.getenv("ROUTING_PROVIDER", "").lower() != "osrm":
        return None
    try:
        return request("route", points, "overview=full&geometries=geojson")["routes"][
            0
        ]["geometry"]
    except Exception:
        return None


def health_check():
    """Return structured health, attribution, and limitation metadata for routing."""
    configured = os.getenv("ROUTING_PROVIDER", "simulated").lower()
    if configured == "osrm":
        try:
            data = request(
                "route",
                [(16.5062, 80.648), (17.385, 78.4867)],
                "overview=false",
            )
            if not data.get("routes"):
                raise ValueError("Empty route response")
            return {
                "configured_provider": "osrm",
                "active_provider": "osrm",
                "healthy": True,
                "fallback_active": False,
                "attribution": OSRM_ATTRIBUTION,
                "truck_restrictions_verified": False,
                "limitations": TRUCK_LIMITATIONS_NOTE,
            }
        except Exception:
            return {
                "configured_provider": "osrm",
                "active_provider": "simulated-road-network",
                "healthy": False,
                "fallback_active": True,
                "attribution": SIMULATED_ATTRIBUTION,
                "truck_restrictions_verified": False,
                "limitations": TRUCK_LIMITATIONS_NOTE,
            }
    return {
        "configured_provider": "simulated",
        "active_provider": "simulated-road-network",
        "healthy": True,
        "fallback_active": False,
        "attribution": SIMULATED_ATTRIBUTION,
        "truck_restrictions_verified": False,
        "limitations": TRUCK_LIMITATIONS_NOTE,
    }


class Network:
    def __init__(self, trips, loads):
        candidates = list(loads)
        self.corridor_pruned_ids = []
        configured_osrm = os.getenv("ROUTING_PROVIDER", "").lower() == "osrm"
        if configured_osrm and len(trips) * 2 + len(candidates) * 2 > 100:
            candidates, pruned = filter_corridor_loads(trips, candidates)
            self.corridor_pruned_ids = [x.id for x in pruned]
        points = []
        for t in trips:
            points.extend(
                [(t.origin_lat, t.origin_lon), (t.destination_lat, t.destination_lon)]
            )
        for x in candidates:
            points.extend(
                [(x.pickup_lat, x.pickup_lon), (x.delivery_lat, x.delivery_lon)]
            )
        points = list(dict.fromkeys(points))
        self.provider = "simulated-road-network"
        self.attribution = SIMULATED_ATTRIBUTION
        self.warning = "Simulated distance ×1.18 at 45 km/h. Truck access unverified."
        self.table = {}
        if configured_osrm:
            try:
                if not 2 <= len(points) <= 100:
                    raise ValueError()
                data = request("table", points, "annotations=distance,duration")
                self.table = {
                    (a, b): (
                        data["distances"][i][j] / 1000,
                        data["durations"][i][j] / 3600,
                    )
                    for i, a in enumerate(points)
                    for j, b in enumerate(points)
                }
                if any(
                    not isfinite(v) or v < 0
                    for pair in self.table.values()
                    for v in pair
                ):
                    raise ValueError()
                self.provider = "osrm"
                self.attribution = OSRM_ATTRIBUTION
                self.warning = "OSRM driving profile. Truck access unverified."
            except Exception:
                self.warning = "OSRM matrix unavailable. " + self.warning

    def leg(self, a, b):
        if self.provider == "osrm" and (a, b) in self.table:
            return self.table[a, b]
        km = haversine(*a, *b) * 1.18
        return km, km / 45
