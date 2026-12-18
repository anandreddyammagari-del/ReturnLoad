# Route planning and economics

The API uses backend/app/fleet_optimization.py. Vehicle availability begins at departure. The end is the earlier of driver availability and the trip duration limit. Every leg uses one matrix. Simulated distance equals 1.18 times Haversine distance with a speed of 45 km/h. The configured OSRM driving table supplies asymmetric kilometres and hours when available, and `filter_corridor_loads` / `within_corridor` prune faraway out-of-corridor shipments before exceeding OSRM's 100-coordinate table limit. One failed matrix invalidates the whole table. Responses disclose fallback and map/routing attribution (`OpenStreetMap contributors`). A five-minute cache and three-second provider timeout limit repeated calls. A trip plan can request separate geometry for the selected order. A straight map line is only a preview. `routing.health_check()` probes OSRM readiness without blocking simulation fallback.

For each leg multiply kilometres by fuel price divided by vehicle mileage plus the non-fuel rupee rate. Subtract the cost of the direct empty journey from route expenses to obtain incremental expense. Subtract that expense from total freight revenue to obtain benefit. For example, another 10 km at ₹95 per litre, 4 km/l and ₹2.20 per km costs ₹259.50. A ₹3,000 load then adds ₹2,740.50 before loading fees, delays and tolls. The separate calculator accepts additional expenses. Earnings use a direct-distance approximation divided among all completed loads on that trip. Each caller sees only authorized records.

Recommendations compare a proposed shipment against existing commitments using `diagnose_compatibility()` so every failing static constraint (`vehicle_type`, `cargo_type`, `dimensions`, `weight`, `volume`, `corridor`) is reported in `constraint_checks` and `reasons`. Defaults assign 40% to remaining detour tolerance, 40% to additional contribution capped at ₹15,000 and 20% to weight utilization. Query parameters `route_weight` and `profit_weight` (also adjustable in the Return loads UI) leave the balance to utilization. A higher route weight rewards shorter diversions. A hard failure always scores zero. `plan()` also emits `unassigned_reasons` explaining why unserved shipments were incompatible, infeasible, or outranked by a higher-benefit combination.

```mermaid
flowchart LR
  A[Trips and existing commitments] --> B[One travel matrix]
  B --> C[Generate ordered pickup and delivery pairs]
  C --> D[Replay load and time after each stop]
  D --> E[Keep cheapest feasible route per subset]
  E --> F[CP-SAT chooses disjoint routes]
  F --> G[Recheck timeline and fleet exclusivity]
  G --> H[Return estimates and proof status]
```

For n loads, precedence leaves (2n)! / 2^n possible orders. Each insertion puts pickup before delivery. Waiting until a window opens consumes driver time. The master picks one route per truck and at most one route containing any shipment. It maximizes summed benefit rounded to paise. Existing loads are mandatory. The API accepts a single trip per physical truck per solve. Greedy starts from highest standalone benefit and keeps feasible improvements.

Complete enumeration covers subsets through three total loads per vehicle. A greedy incumbent can carry more. A route is limited to eight loads and up to 1,200 candidate orders, or 100 inside greedy selection. Larger sets try a deadline-first order too. The default two-second search budget applies to column generation and CP-SAT. Baseline construction, current subset evaluation, final replay and network time can extend elapsed time. Only optimal means a complete proof under the model. feasible_restricted excludes unexplored alternatives, feasible_time_limited retains an incumbent and best_found_greedy has no proof. No feasible order found within a cap is inconclusive.

## What-if comparison

The four policies use the same read-only copy of trips, commitments and candidates. The empty policy declines all new loads and keeps existing commitments. In a scenario, cancelling a load removes it from consideration. Removing a truck returns its commitments to the candidate pool and flags them in requires_reassignment. The optimizer can leave them unassigned. The response shows additions and removals, revenue and expense changes, distance, carbon estimate and utilization differences. A dispatcher must review and separately authorize operational changes. Scenario IDs cannot be treated as bookings.

Cargo checks use fixed-axis length_m, width_m and height_m when supplied. They cannot establish packing, loading clearance, axle loads or stability. Refrigeration requires an appropriate truck. Vehicle restrictions such as bridge limits, height, freight access and road closures require a verified provider and dispatch review. Stops have zero service time. In-progress jobs are modeled from their original pickup. This is a planning tool, not an execution controller.

