"""Deterministic corridor workloads. Only elapsed time depends on the host."""

from types import SimpleNamespace as Row
from datetime import datetime, timedelta
from pathlib import Path
import csv, json, sys, random, platform, time, statistics, os

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "backend"))
from app.fleet_optimization import plan
from importlib.metadata import version


def case(seed, n, m):
    rng = random.Random(seed)
    start = datetime(2027, 1, 1)
    fleet = []
    loads = []
    for i in range(n):
        t = Row(
            id=str(i),
            origin_lat=16.5062,
            origin_lon=80.648,
            destination_lat=17.385,
            destination_lon=78.4867,
            departure_at=start,
            max_route_hours=12,
            max_detour_km=80,
        )
        v = Row(
            id=str(i),
            active=True,
            mileage_kmpl=4 + i * 0.2,
            operating_cost_per_km=2.2,
            capacity_tonnes=6 + i,
            capacity_m3=20 + i * 3,
            vehicle_type="container_truck",
            driver_available_until=None,
        )
        fleet.append((t, v, []))
    for i in range(m):
        loads.append(
            Row(
                id=str(i),
                pickup_lat=16.5 + rng.random() * 0.4,
                pickup_lon=80.64 - rng.random() * 0.7,
                delivery_lat=17.385,
                delivery_lon=78.4867,
                pickup_city="Corridor",
                delivery_city="Hyderabad",
                weight_tonnes=rng.randint(1, 6),
                volume_m3=rng.randint(2, 15),
                price_inr=rng.randint(1500, 8500),
                cargo_type="general",
                compatible_vehicle_types=None,
                cargo_dimensions_json=None,
                pickup_from=None,
                delivery_from=None,
                pickup_by=start + timedelta(hours=rng.randint(1, 5)),
                deliver_by=start + timedelta(hours=rng.randint(6, 11)),
            )
        )
    return fleet, loads


def run(repeats=5):
    os.environ["ROUTING_PROVIDER"] = "simulated"
    rows = []
    strategies = ["empty", "first", "greedy", "optimized"]
    for n, m in [(1, 3), (2, 6), (3, 9), (4, 12)]:
        for seed in [7, 23, 42, 67, 99]:
            fleet, loads = case(seed, n, m)
            for name in strategies:
                # Warmup once, then measure multiple independent executions for runtime distribution.
                r = plan(fleet, loads, name)
                timings = []
                for _ in range(repeats):
                    start = time.perf_counter()
                    r = plan(fleet, loads, name)
                    timings.append((time.perf_counter() - start) * 1000)
                timings.sort()
                p95_idx = min(len(timings) - 1, max(0, int(round(0.95 * (len(timings) - 1)))))
                rows.append(
                    dict(
                        strategy=name,
                        seed=seed,
                        vehicles=n,
                        loads=m,
                        repeats=repeats,
                        shipments_completed=len(r["assignments"]),
                        unassigned=len(r["unassigned_shipment_ids"]),
                        distance_km=round(r["distance_km"], 3),
                        empty_km=round(r["empty_km"], 3),
                        empty_percent=round(100 * r["empty_km"] / r["distance_km"], 4),
                        utilization_percent=round(100 * r["utilization"], 4),
                        gross_revenue_inr=round(r["revenue"], 2),
                        expenses=round(r["expenses"], 2),
                        contribution=round(r["revenue"] - r["expenses"], 2),
                        incremental_financial_benefit_inr=round(r["contribution"], 2),
                        fuel_l=round(r["litres"], 4),
                        co2_kg=round(r["litres"] * 2.68, 4),
                        constraint_violations=r["constraint_violations"],
                        runtime_ms=round(statistics.median(timings), 4),
                        runtime_min_ms=round(timings[0], 4),
                        runtime_mean_ms=round(statistics.mean(timings), 4),
                        runtime_p95_ms=round(timings[p95_idx], 4),
                        runtime_max_ms=round(timings[-1], 4),
                        solver_status=r["status"],
                    )
                )
    out = root / "artifacts"
    cpu = (
        next(
            (
                l.split(":")[-1].strip()
                for l in Path("/proc/cpuinfo").read_text().splitlines()
                if "model name" in l
            ),
            platform.processor(),
        )
        if Path("/proc/cpuinfo").exists()
        else platform.processor()
    )
    data = dict(
        cpu=cpu,
        platform=platform.platform(),
        python=platform.python_version(),
        ortools=version("ortools"),
        seconds=2,
        repeats_per_case=repeats,
        results=rows,
    )
    (out / "benchmark.json").write_text(json.dumps(data, indent=2))
    with (out / "benchmark.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    render_charts(rows, out)


def render_charts(rows, out):
    from math import log10, floor, ceil

    strategies = ["empty", "first", "greedy", "optimized"]
    cases_count = len(rows) // len(strategies)
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="740" height="240" style="background:white;font:16px sans-serif"><text x="16" y="24">Mean incremental benefit (INR) · {cases_count} synthetic cases per strategy</text>'
    ]
    left = floor(log10(max(0.001, min(row["runtime_min_ms"] for row in rows))))
    right = ceil(log10(max(row["runtime_max_ms"] for row in rows)))

    def position(ms):
        return 140 + 460 * (log10(max(0.001, ms)) - left) / max(1, right - left)

    runtime = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 780 272" width="780" height="272" style="background:white;font:14px sans-serif;fill:#16334b"><text x="18" y="26" font-size="17" font-weight="bold">Planning time in milliseconds · logarithmic scale ({rows[0]["repeats"]} repeats/case)</text><text x="18" y="48">Line spans minimum to maximum. Dot marks the median of {cases_count} case medians.</text>'
    ]
    for tick in range(left, right + 1):
        x = position(10**tick)
        runtime.append(
            f'<path d="M{x} 65V231" stroke="#d9e6ed"/><text x="{x}" y="253" text-anchor="middle">{10**tick:g}</text>'
        )
    summary_lines = []
    for i, k in enumerate(strategies):
        group = [r for r in rows if r["strategy"] == k]
        mean = statistics.mean(r["incremental_financial_benefit_inr"] for r in group)
        medians = sorted(r["runtime_ms"] for r in group)
        overall_min = min(r["runtime_min_ms"] for r in group)
        overall_max = max(r["runtime_max_ms"] for r in group)
        overall_median = statistics.median(medians)
        line = f"{k} {round(mean, 2)} {round(statistics.mean(r['empty_percent'] for r in group), 2)} {sum(r['shipments_completed'] for r in group)} {[round(overall_min, 3), round(overall_median, 3), round(overall_max, 3)]}"
        print(line)
        summary_lines.append(line)
        y = 85 + i * 42
        runtime.append(
            f'<text x="18" y="{y + 5}">{k}</text><path d="M{position(overall_min)} {y}H{position(overall_max)}" stroke="#287b6b" stroke-width="4"/><circle cx="{position(overall_median)}" cy="{y}" r="6" fill="#173b54"/><text x="625" y="{y + 5}">{overall_median:.3f} ms</text>'
        )
        y = 60 + 45 * i
        svg.append(
            f'<text x="16" y="{y}">{k}</text><rect x="130" y="{y - 16}" height="20" width="{mean / 65}" fill="#05755c"/><text x="{140 + mean / 65}" y="{y}">{mean:.0f}</text>'
        )
    (out / "runtime.svg").write_text("".join(runtime) + "</svg>", encoding="utf8")
    (out / "benchmark.svg").write_text("".join(svg) + "</svg>", encoding="utf8")
    (out / "summary.txt").write_text("\n".join(summary_lines) + "\n", encoding="utf8")


if __name__ == "__main__":
    run()
