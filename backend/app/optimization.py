"""Compatibility API for callers with additive estimates and no stop coordinates.

The operational API uses fleet_optimization.plan. This smaller knapsack cannot
represent unloading between pickups or shared trip costs.
"""

from dataclasses import dataclass
from itertools import combinations
from math import fsum, isfinite


@dataclass
class Candidate:
    id: str
    weight: float
    volume: float
    contribution: float
    detour: float
    score: float


def optimize(candidates, max_weight, max_volume, max_detour, max_candidates=18):
    limits = (max_weight, max_volume, max_detour)
    if not all(isfinite(v) and v >= 0 for v in limits):
        raise ValueError("Invalid capacity")

    def fits(rows):
        return all(
            fsum(getattr(row, name) for row in rows) <= limit
            for name, limit in zip(("weight", "volume", "detour"), limits)
        )

    pool = []
    seen = set()
    for row in candidates:
        if row.id in seen:
            raise ValueError("Duplicate shipment")
        seen.add(row.id)
        if (
            not all(
                isfinite(v)
                for v in (row.weight, row.volume, row.detour, row.contribution)
            )
            or min(row.weight, row.volume, row.detour) < 0
        ):
            raise ValueError("Invalid load")
        if row.contribution > 0 and fits([row]):
            pool.append(row)
    chosen = []
    if len(pool) > min(max_candidates, 18):
        for row in sorted(
            pool, key=lambda x: (-x.contribution / max(x.weight, 0.01), x.id)
        ):
            if fits([*chosen, row]):
                chosen.append(row)
        status, proof = "best_found_greedy", "heuristic"
    else:
        subsets = (
            items
            for size in range(len(pool) + 1)
            for items in combinations(pool, size)
            if fits(items)
        )
        chosen = max(subsets, key=lambda items: fsum(x.contribution for x in items))
        status, proof = "optimal_enumeration", "proven_for_candidate_set"
    return dict(
        shipment_ids=[x.id for x in chosen],
        total_weight=round(fsum(x.weight for x in chosen), 2),
        total_volume=round(fsum(x.volume for x in chosen), 2),
        contribution=round(fsum(x.contribution for x in chosen), 2),
        status=status,
        optimality=proof,
    )
