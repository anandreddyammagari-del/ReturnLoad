# ReturnLoad
## Selecting freight for a planned return journey under capacity and time constraints

**B.Tech project report · Artificial Intelligence and Machine Learning · 18 December 2026**

### Abstract

A truck returning from Vijayawada to Hyderabad has a fixed destination and limited time. A shipment with a high payment can require an expensive diversion or prevent a second pickup. ReturnLoad compares complete routes for multiple trucks and explains which loads fit. The platform combines constrained planning, booking transactions and an independently evaluated demand forecast. Across 20 synthetic cases (`(1,3)` to `(4,12)` with 5 timed repeats per case) the route selector gained ₹1,281.54 per case over a greedy method, with a longer median runtime (239.913 ms vs 9.581 ms). Both tree models had higher holdout error than the historical mean. These results support a classroom demonstration and identify questions for a field study.

### 1. Problem statement and objectives

Given planned return trips, available shipments and commitments, choose which truck carries each load and in what order it visits stops. The decision must preserve existing commitments and may leave optional loads unserved. A plan should help an operator answer four questions.

1. Can the truck pick up and deliver on time while staying within its load and driving limits?
2. What does the load add after paying for the extra distance?
3. Can a different combination produce a greater benefit across the fleet?
4. Can another user reserve the same freight before this plan is committed?

The evaluation also asks whether calendar and city features predict daily freight demand better than a historical mean. Forecasting is a separate experiment. Its failure must leave dispatch planning available.

### 2. Literature survey

Parragh, Doerner and Hartl (2008) distinguish requests with paired endpoints from other pickup and delivery problems. A ReturnLoad shipment belongs to the paired class because one truck must collect and then deliver that specific shipment. See [A survey on pickup and delivery problems, Part II](https://prolog.univie.ac.at/research/surveyPDP/PDPsurveyPart2_web.pdf).

The OR-Tools guides illustrate [same-vehicle pairing and precedence](https://developers.google.com/optimization/routing/pickup_delivery) and [arrival windows with waiting](https://developers.google.com/optimization/routing/vrptw). ReturnLoad implements those rules in a route evaluator. It then uses a binary route-selection model. The [CP-SAT status documentation](https://developers.google.com/optimization/cp/cp_solver) explains why a feasible solution can lack a proof of optimality. A proof over an incomplete route list also leaves the full problem unresolved.

Breiman's [Random Forests (2001)](https://link.springer.com/article/10.1023/A:1010933404324) describes combining randomized tree predictors. Chen and Guestrin's [XGBoost (2016)](https://arxiv.org/abs/1603.02754) describes a scalable tree boosting system. Both can model nonlinear relationships. Their suitability for a particular city and day must be tested against a simple baseline on later data.

### 3. Methodology

For a vehicle let D₀ be its direct empty-return distance, D the proposed route distance, p the fuel price per litre, m the mileage in km/litre, c the non-fuel variable cost per kilometre and R the sum of freight payments. The model assumes constant mileage for the vehicle.

- Unit cost = p / m + c
- Full route contribution = R − D × unit cost
- Incremental benefit = R − (D − D₀) × unit cost

A truck already heading home earns ₹3,000 for a load that adds 10 km. At ₹95/litre, 4 km/litre and ₹2.20/km in other costs, each additional kilometre costs ₹25.95. The load adds ₹2,740.50 before any extra tolls, handling or waiting charges. Whether the freight covers the whole return journey is a separate question.

The recommender first rejects infeasible additions. For feasible loads it combines route fit, incremental contribution and weight utilization with default weights of 40%, 40% and 20%. The ranking helps the operator inspect single loads. The fleet objective directly maximizes monetary benefit.

### 4. Algorithm and implementation

1. Read authorized trips, vehicle limits and current bookings. A what-if request edits copies of these inputs.
2. Build a distance and duration matrix. Offline experiments use 1.18 times great-circle distance and 45 km/h. Optional OSRM estimates use a driving profile. A failed matrix triggers an explicit simulation warning.
3. Generate candidate pickup and delivery orders. Advance a clock over each leg, wait for opening times and update weight and volume after each stop. Reject duplicates, incompatible cargo, missed windows, excessive diversions or excessive duty time.
4. Retain the best feasible order found for each subset. A binary variable represents choosing a particular route for a particular vehicle. Select exactly one route per vehicle, use a shipment at most once and include existing commitments. CP-SAT maximizes total incremental benefit in paise.
5. Validate the selected stop records, recompute each route and check fleet-wide exclusivity. Preserve a feasible greedy incumbent when the search cannot improve it. Report the search status and unassigned IDs.

With n paired shipments, precedence alone permits (2n)! / 2ⁿ orders. Three shipments permit 90 orders. Four already permit 2,520. The implementation enumerates subsets through three total shipments per vehicle when time permits. Larger routes use restricted ordering and a greedy candidate with an eight-load limit. A two-second default search budget excludes some setup and validation work. See [algorithm details](ALGORITHMS.md).

The [architecture](../ARCHITECTURE.md) uses React, TypeScript and Leaflet for interaction, FastAPI for policy and calculations, and PostgreSQL for durable reservations. A preview can become stale. During booking the service locks the affected rows, checks feasibility again and relies on an active-shipment unique index. PostgreSQL documents the behavior of [row-level locks](https://www.postgresql.org/docs/current/explicit-locking.html). Redis supports login throttling. Tracking requires trip authorization and owner consent. Revocation removes stored points.

### 5. Experimental design and results

Five random seeds each produced 1-truck/3-load, 2-truck/6-load, 3-truck/9-load and 4-truck/12-load workloads (20 cases, 150 offered shipments). Each case ran a warmup followed by 5 timed repeats per strategy (400 timed planning runs). The four strategies received identical freight, vehicle costs and time limits for each workload. The table reports means for financial benefit and empty distance share, totals for planned deliveries and medians for runtime.

| Policy | Benefit per case | Empty share | Loads planned | Median ms |
|---|---:|---:|---:|---:|
| Empty return | ₹0 | 100% | 0 | 0.513 |
| First feasible | ₹9,203.34 | 16.36% | 50 | 0.510 |
| Greedy | ₹17,513.40 | 13.49% | 80 | 9.581 |
| Route selection | ₹18,794.94 | 12.81% | 89 | 239.913 |

![Mean additional benefit across matched cases](../artifacts/benchmark.svg)

All 80 plans passed the implemented checks. Route selection improved 14 cases and tied 6. It retained the greedy candidate, which favors a non-worse result by design. Five optimized cases had proofs under the model. Fifteen used a restricted search. The median route-selection time was about 25 times the greedy median.

The mean full-trip contribution turned positive (**+₹469.11**) for route selection once 4-truck/12-load consolidation was included, while remaining negative (**−₹812.43**) for greedy selection. Empty kilometres fell, yet modeled CO₂ rose from 471.25 to 482.95 kg per case relative to returning empty because detours increased distance (though route selection emitted 3.38 kg less CO₂ than greedy). The experiment ignores alternative transport for unserved shipments. It cannot establish network-wide emissions savings. See [full results and reproduction steps](BENCHMARK_RESULTS.md).

### 6. Demand prediction

The training pipeline converted 500 synthetic shipments into daily city counts including zero-demand days. City codes were learned on the training dates. The first holdout date was 8 August 2025. There were 7,488 training and 1,885 test rows. Mean absolute error measures the average size of a miss. Root mean squared error gives greater weight to larger mistakes. Both use shipments per city-day.

| Model | MAE | RMSE |
|---|---:|---:|
| Training mean | 0.10086 | 0.22649 |
| Random Forest | 0.12456 | 0.26408 |
| XGBoost | 0.11180 | 0.23209 |

The training mean had the lowest errors. Sparse synthetic counts provide little evidence of stable, predictable demand. The appropriate next comparison uses permissioned operational records, multiple chronological evaluation windows and simple seasonal baselines. See [model metadata and interpretation](ML_MODELS.md).

### 7. Verification

The planner matched exhaustive assignment and permutation searches on five small seeded instances. Two synchronized PostgreSQL booking races each gave exactly one successful reservation and one conflict. PostgreSQL passed 46 backend tests with 85.13% backend statement coverage. SQLite passed 44 with two database-specific skips. Vitest passed 6 checks and Chromium Playwright passed 5 checks. The [test report](TEST_REPORT.md) describes scope, coverage and reproduction.

### 8. Limitations and conclusion

The model assumes constant mileage, zero service time, one trip per truck per solve and fixed-axis dimensions. It cannot establish safe loading, axle distribution or road access. A verified truck router, realistic dwell times, driver records and measured costs are needed for a dispatch pilot. Real GPS reliability, sustained concurrency, accessibility and multi-tenant isolation require further evaluation.

Under the tested assumptions, combining compatible freight increased estimated incremental benefit in nine cases at a computation cost. A greedy plan is a useful quick reference. A dispatcher can inspect the slower plan when more time is available and review the proof status before acting. The forecasting result illustrates why a simple baseline should remain part of an AI project.
