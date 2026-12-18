"""Generate feasible route columns and pack disjoint columns with CP-SAT."""

import json, time
from datetime import timezone, timedelta
from itertools import combinations
from app.routing import Network

try:
    from ortools.sat.python import cp_model
except ImportError:
    cp_model = None


def utc(d):
    return d.astimezone(timezone.utc) if d.tzinfo else d.replace(tzinfo=timezone.utc)


def diagnose_compatibility(v, x):
    """Evaluate all static vehicle-shipment compatibility rules without early exit."""
    checks = []
    allowed = [a.strip().lower() for a in (x.compatible_vehicle_types or "").split(",") if a.strip()]
    vtype_ok = not allowed or v.vehicle_type.lower() in allowed
    checks.append(("vehicle_type", vtype_ok, "" if vtype_ok else "Vehicle type excluded"))

    cargo_lower = x.cargo_type.lower()
    if cargo_lower in ("hazardous", "dangerous_goods", "class_1"):
        checks.append(("cargo_type", False, "Unsupported cargo"))
    elif cargo_lower in ("cold_chain", "refrigerated") and v.vehicle_type.lower() != "refrigerated":
        checks.append(("cargo_type", False, "Requires refrigeration"))
    else:
        checks.append(("cargo_type", True, ""))

    dims_ok = True
    for k, n in json.loads(x.cargo_dimensions_json or "{}").items():
        if not 0 < n <= (getattr(v, k, None) or 0):
            dims_ok = False
            break
    checks.append(("dimensions", dims_ok, "" if dims_ok else "Cargo exceeds or lacks verified vehicle dimensions"))

    weight_ok = x.weight_tonnes <= v.capacity_tonnes
    checks.append(("weight", weight_ok, "" if weight_ok else "Weight capacity exceeded"))

    vol_ok = x.volume_m3 <= v.capacity_m3
    checks.append(("volume", vol_ok, "" if vol_ok else "Volume capacity exceeded"))
    return checks


def compatible(v, x):
    for _, passed, reason in diagnose_compatibility(v, x):
        if not passed:
            return reason
    return None


def replay(t, v, order, net, fuel=95):
    """Rebuild occupancy, costs and times from an ordered list of events."""
    if not v.active:
        raise ValueError("Inactive vehicle")
    start = now = utc(t.departure_at)
    pt = (t.origin_lat, t.origin_lon)
    end = (t.destination_lat, t.destination_lon)
    base = net.leg(pt, end)[0]
    distance = empty = tonne_km = w = m = revenue = 0
    stops = []
    onboard = set()
    seen = set()
    for x, pick in [*order, (None, False)]:
        dest = (
            end
            if x is None
            else (x.pickup_lat, x.pickup_lon)
            if pick
            else (x.delivery_lat, x.delivery_lon)
        )
        km, hours = net.leg(pt, dest)
        distance += km
        tonne_km += km * w
        if not onboard:
            empty += km
        now += timedelta(hours=hours)
        pt = dest
        if x is None:
            break
        if pick:
            reason = compatible(v, x)
            if reason:
                raise ValueError(reason)
            if x.id in seen:
                raise ValueError("Duplicate pickup")
            seen.add(x.id)
            onboard.add(x.id)
            revenue += x.price_inr
            earliest, latest = x.pickup_from, x.pickup_by
        else:
            if x.id not in onboard:
                raise ValueError("Delivery before pickup")
            onboard.remove(x.id)
            earliest, latest = x.delivery_from, x.deliver_by
        if earliest:
            now = max(now, utc(earliest))
        if now > utc(latest):
            raise ValueError(
                "Pickup deadline missed" if pick else "Delivery deadline missed"
            )
        service_minutes = int(getattr(x, "service_minutes", 0) or 0)
        depart = now + timedelta(minutes=service_minutes)
        w += x.weight_tonnes if pick else -x.weight_tonnes
        m += x.volume_m3 if pick else -x.volume_m3
        if w > v.capacity_tonnes + 1e-9 or m > v.capacity_m3 + 1e-9:
            raise ValueError("Combined capacity exceeded")
        stops.append(
            dict(
                shipment_id=x.id,
                kind="pickup" if pick else "delivery",
                city=x.pickup_city if pick else x.delivery_city,
                latitude=pt[0],
                longitude=pt[1],
                arrival=now.isoformat(),
                departure=depart.isoformat(),
                service_minutes=service_minutes,
                occupancy_tonnes=round(w, 6),
                occupancy_m3=round(m, 6),
                leg_km=km,
            )
        )
        now = depart
    if onboard:
        raise ValueError("Incomplete route")
    if distance - base > t.max_detour_km + 1e-8:
        raise ValueError("Detour exceeds limit")
    if (
        now > start + timedelta(hours=t.max_route_hours)
        or v.driver_available_until
        and now > utc(v.driver_available_until)
    ):
        raise ValueError("Driver hours exceeded")
    rate = fuel / v.mileage_kmpl + v.operating_cost_per_km
    expense = distance * rate
    return dict(
        trip_id=t.id,
        shipment_ids=sorted(seen),
        stops=stops,
        distance_km=distance,
        empty_km=empty,
        tonne_km=tonne_km,
        capacity_km=distance * v.capacity_tonnes,
        detour_km=max(0, distance - base),
        arrival=now.isoformat(),
        duration_hours=(now - start).total_seconds() / 3600,
        revenue=revenue,
        expenses=expense,
        benefit=round(revenue - (distance - base) * rate, 2),
        litres=distance / v.mileage_kmpl,
    )


def sequences(loads):
    if not loads:
        yield []
        return
    x = loads[-1]
    for seq in sequences(loads[:-1]):
        for i, j in combinations(range(len(seq) + 2), 2):
            a = seq.copy()
            a.insert(i, (x, True))
            a.insert(j, (x, False))
            yield a


def best(t, v, loads, net, fuel=95, limit=1200):
    winner = None
    reason = "Search limit reached"
    if len(loads) > 8:
        raise ValueError("Route exceeds eight-load planning limit")
    for load in loads:
        reason = compatible(v, load)
        if reason:
            raise ValueError(reason)
    if len(loads) > 3:
        # Include a consolidation candidate before truncating the search.
        initial = [(a, True) for a in sorted(loads, key=lambda a: utc(a.pickup_by))]
        initial.extend(
            (a, False) for a in sorted(loads, key=lambda a: utc(a.deliver_by))
        )
        try:
            winner = replay(t, v, initial, net, fuel)
            if winner["detour_km"] == 0 and net.provider == "simulated-road-network":
                return winner
        except ValueError:
            pass
    for i, seq in enumerate(sequences(loads)):
        if i >= limit:
            break
        try:
            r = replay(t, v, seq, net, fuel)
        except ValueError as exc:
            reason = str(exc)
            continue
        if not winner or r["distance_km"] < winner["distance_km"]:
            winner = r
    if not winner:
        raise ValueError(
            "No feasible order found within search limit" if len(loads) > 3 else reason
        )
    return winner


def plan(fleet, loads, strategy="optimized", fuel=95, seconds=2):
    # fleet contains (trip, vehicle, mandatory loads)
    all_loads = loads + [x for _, _, fixed in fleet for x in fixed]
    lookup = {x.id: x for x in all_loads}
    if len(lookup) != len(all_loads) or len({v.id for _, v, _ in fleet}) != len(fleet):
        raise ValueError("Duplicate shipment or vehicle")
    net = Network([t for t, _, _ in fleet], all_loads)
    deadline = time.monotonic() + seconds
    columns = []
    chosen = []
    used = set()
    complete = True
    for t, v, fixed in fleet:
        root = best(t, v, fixed, net, fuel)
        eligible = [x for x in loads if not compatible(v, x)]
        if len(fixed) > 3:
            complete = False
        # Always retain a deterministic feasible incumbent.
        current = root
        keep = fixed[:]
        if strategy != "empty":

            def individual(x):
                try:
                    return best(t, v, fixed + [x], net, fuel, 100)["benefit"]
                except ValueError:
                    return float("-inf")

            ordered = (
                eligible
                if strategy == "first"
                else sorted(eligible, key=individual, reverse=True)
            )
            for x in ordered:
                if x.id in used:
                    continue
                try:
                    r = best(t, v, keep + [x], net, fuel, 100)
                except ValueError:
                    continue
                if strategy == "first" or r["benefit"] > current["benefit"]:
                    keep.append(x)
                    current = r
                    used.add(x.id)
                    if strategy == "first":
                        break
        chosen.append(current)
        options = {tuple(r["shipment_ids"]): r for r in [root, current]}
        if strategy == "optimized":
            for n in range(1, len(eligible) + 1):
                if n + len(fixed) > 3 or time.monotonic() >= deadline:
                    complete = False
                    break
                for subset in combinations(eligible, n):
                    if time.monotonic() >= deadline:
                        complete = False
                        break
                    try:
                        r = best(t, v, fixed + list(subset), net, fuel)
                    except ValueError:
                        continue
                    options[tuple(r["shipment_ids"])] = r
        columns.append(list(options.values()))
    status = "best_found_greedy" if strategy == "optimized" else strategy
    if strategy == "optimized" and cp_model and fleet and time.monotonic() < deadline:
        model = cp_model.CpModel()
        pairs = []
        by_load = {}
        for group in columns:
            flags = [model.NewBoolVar("") for _ in group]
            model.AddExactlyOne(flags)
            for flag, r in zip(flags, group):
                pairs.append((flag, r))
                for key in r["shipment_ids"]:
                    by_load.setdefault(key, []).append(flag)
        for flags in by_load.values():
            model.AddAtMostOne(flags)
        model.Maximize(sum(round(r["benefit"] * 100) * flag for flag, r in pairs))
        solver = cp_model.CpSolver()
        solver.parameters.num_search_workers = 1
        solver.parameters.max_time_in_seconds = max(0.001, deadline - time.monotonic())
        result = solver.Solve(model)
        if result in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            trial = [r for flag, r in pairs if solver.BooleanValue(flag)]
            if (
                sum(r["benefit"] for r in trial)
                >= sum(r["benefit"] for r in chosen) - 0.0001
            ):
                chosen = trial
                status = (
                    "optimal"
                    if complete and result == cp_model.OPTIMAL
                    else "feasible_time_limited"
                    if complete
                    else "feasible_restricted"
                )
    # Check published stop data separately from generation and replay.
    violations = []
    for (t, v, fixed), route in zip(fleet, chosen):
        onboard = {}
        delivered = set()
        last = utc(t.departure_at)
        for stop in route["stops"]:
            key = stop["shipment_id"]
            item = lookup[key]
            pickup = stop["kind"] == "pickup"
            at = type(last).fromisoformat(stop["arrival"])
            low, high = (
                (item.pickup_from, item.pickup_by)
                if pickup
                else (item.delivery_from, item.deliver_by)
            )
            if at < last or at > utc(high) or low and at < utc(low):
                violations.append("schedule")
            last = type(last).fromisoformat(stop.get("departure") or stop["arrival"])
            if pickup:
                if key in delivered or key in onboard or compatible(v, item):
                    violations.append("pickup")
                onboard[key] = item
            else:
                if onboard.pop(key, None) is None:
                    violations.append("precedence")
                delivered.add(key)
            if (
                sum(a.weight_tonnes for a in onboard.values())
                > v.capacity_tonnes + 1e-9
                or sum(a.volume_m3 for a in onboard.values()) > v.capacity_m3 + 1e-9
            ):
                violations.append("capacity")
        if (
            onboard
            or delivered != set(route["shipment_ids"])
            or route["detour_km"] > t.max_detour_km + 1e-8
            or route["duration_hours"] > t.max_route_hours
        ):
            violations.append("route")
    if violations:
        raise ValueError("Invalid plan: " + ",".join(violations))
    assigned = set()
    assignments = []
    for (t, v, fixed), r in zip(fleet, chosen):
        seq = [(lookup[a["shipment_id"]], a["kind"] == "pickup") for a in r["stops"]]
        if (
            replay(t, v, seq, net, fuel) != r
            or assigned.intersection(r["shipment_ids"])
            or any(x.id not in r["shipment_ids"] for x in fixed)
        ):
            raise ValueError("Route validation failed")
        assigned.update(r["shipment_ids"])
        assignments.extend(
            dict(
                trip_id=t.id,
                shipment_id=k,
                weight_tonnes=lookup[k].weight_tonnes,
                volume_m3=lookup[k].volume_m3,
            )
            for k in r["shipment_ids"]
        )

    def total(k):
        return sum(r[k] for r in chosen)

    unassigned_ids = sorted(set(lookup) - assigned)
    unassigned_reasons = {}
    for uid in unassigned_ids:
        if not fleet:
            unassigned_reasons[uid] = "No active vehicle available in fleet"
            continue
        item = lookup[uid]
        static_reasons = [compatible(v, item) for _, v, _ in fleet]
        if all(static_reasons):
            unassigned_reasons[uid] = static_reasons[0]
            continue
        # Check if feasible standalone on at least one truck with its existing fixed loads.
        standalone_reasons = []
        feasible_alone = False
        for t, v, fixed in fleet:
            if compatible(v, item):
                continue
            try:
                best(t, v, fixed + [item], net, fuel, 100)
                feasible_alone = True
                break
            except ValueError as exc:
                standalone_reasons.append(str(exc))
        if feasible_alone:
            unassigned_reasons[uid] = "Outranked by higher-benefit shipment combination"
        else:
            unassigned_reasons[uid] = standalone_reasons[0] if standalone_reasons else "Infeasible under fleet constraints"

    return dict(
        routes=chosen,
        assignments=assignments,
        shipment_ids=sorted(assigned),
        unassigned_shipment_ids=unassigned_ids,
        unassigned_reasons=unassigned_reasons,
        status=status,
        optimality="ortools_proven" if status == "optimal" else "unproven",
        provider=net.provider,
        attribution=net.attribution,
        warning=net.warning,
        contribution=round(total("benefit"), 2),
        distance_km=total("distance_km"),
        empty_km=total("empty_km"),
        utilization=total("tonne_km") / max(0.000001, total("capacity_km")),
        litres=total("litres"),
        expenses=total("expenses"),
        revenue=total("revenue"),
        constraint_violations=len(violations),
        validated=True,
    )
