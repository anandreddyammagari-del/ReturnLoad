# Corridor experiment · 18 December 2026

**Question.** Does selecting whole vehicle routes increase incremental contribution enough to justify extra computation on this synthetic workload?

Run `python benchmarks/run_benchmark.py` from the repository root with the backend dependencies. The [JSON](../artifacts/benchmark.json) records the machine, software, and per-case runtime distributions. The [CSV](../artifacts/benchmark.csv) contains all 80 experiment rows. The original `benchmarks/results.json` is historical and uses a different method.

![Mean incremental benefit by strategy](../artifacts/benchmark.svg)

| Policy | Mean additional INR | Mean empty distance share | Loads served across 20 cases | Min / median / p95 / max ms |
|---|---:|---:|---:|---:|
| Empty | 0 | 100% | 0 | 0.103 / 0.513 / 1.207 / 1.207 |
| First feasible per truck | 9,203.34 | 16.36% | 50 | 0.123 / 0.510 / 1.267 / 1.267 |
| Greedy | 17,513.40 | 13.49% | 80 | 0.364 / 9.581 / 54.745 / 54.745 |
| Route selection | 18,794.94 | 12.81% | 89 | 2.821 / 239.913 / 1,862.770 / 1,862.770 |

![Measured runtime distribution](../artifacts/runtime.svg)

Seeds 7, 23, 42, 67 and 99 each generated four workloads of 1/3, 2/6, 3/9 and 4/12 vehicles/shipments (20 cases total, offering 150 shipments across all cases). Each case ran a warmup followed by 5 timed repeats per strategy (400 timed planning runs total). All vehicles return to Hyderabad. Pickups vary spatially, weights span 1–6 t, volumes 2–15 m³, and freight ranges from ₹1,500 to ₹8,500. Each algorithm sees the same windows, 80 km detour allowance, 12-hour shift, operating rates and offline leg model. Fuel costs ₹95/litre. Mileage starts at 4 km/litre and increases by 0.2 per truck. Maintenance costs ₹2.20/km. CO₂ uses the illustrative 2.68 kg/litre factor. Empty kilometres sum legs with no freight. Utilization weights carried tonnes by leg distance.

## Operating results

The following figures are arithmetic means across the 20 cases. The last column sums unassigned shipments across the 150 offered loads.

| Policy | Empty km | Utilization | Revenue ₹ | Expenses ₹ | Revenue less expenses ₹ | Litres | Estimated CO₂ kg | Unassigned total |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Empty | 736.89 | 0% | 0 | 18,325.84 | −18,325.84 | 175.84 | 471.25 | 150 |
| First feasible | 121.68 | 48.30% | 9,500.90 | 18,623.40 | −9,122.50 | 178.69 | 478.90 | 100 |
| Greedy | 105.73 | 65.10% | 18,100.30 | 18,912.74 | −812.43 | 181.47 | 486.33 | 70 |
| Route selection | 96.23 | 69.56% | 19,250.35 | 18,781.24 | +469.11 | 180.20 | 482.95 | 61 |

With 4-truck/12-load consolidation included, mean full-trip contribution turned positive (+₹469.11) for route selection while remaining negative (−₹812.43) for greedy selection. Empty kilometres fell substantially, though modeled CO₂ still rose from 471.25 kg (empty) to 482.95 kg (route selection) because detours increased total distance; notably, route selection produced 3.38 kg less CO₂ per case than greedy (486.33 kg) by packing stops more efficiently. A broader network analysis would have to account for how the 61 unassigned loads travel.

## Runtime and interpretation

The runner executed inside the Linux container runtime on an AMD Ryzen 9 8945HS, Python 3.12.16 and OR-Tools 9.15.6755 with one solver worker and a two-second budget.

Route selection gained ₹1,281.54 per case on average over greedy matching and required about 25 times the median greedy runtime (239.913 ms vs 9.581 ms, reaching up to 1,862.770 ms on larger 4-truck/12-load cases). It improved 14 cases and tied 6. Five small `(1,3)` cases had proven optimality and 15 larger cases were `feasible_restricted`. All 80 plans passed independent validation with zero constraint violations. The counts describe synthetic planned shipments and do not establish realized field savings or statistical significance.

