# ReturnLoad technical interview guide

1. **What problem does ReturnLoad solve?** It helps carriers find feasible paying freight for an already planned return journey.
2. **Why is it not a normal marketplace?** Each offer is evaluated against a scheduled trip, current bookings and the cost of a detour.
3. **What is a hard constraint?** A capacity, timing, route, cargo or authorization rule that cannot be traded away by scoring.
4. **What is the score formula?** Route fit 40%, incremental contribution 40% and weight utilization 20% by default. Deadlines are mandatory.
5. **Can score override capacity?** No. A failed hard constraint forces a zero recommendation score.
6. **Why use Haversine?** It estimates great-circle distance cheaply. The simulated provider multiplies it by 1.18 to approximate travel distance.
7. **How is road uncertainty handled?** The local provider is labelled simulated and warns about truck restrictions.
8. **What does contribution mean?** Freight revenue minus estimated variable trip expenses.
9. **How is incremental benefit calculated?** Subtract empty-trip contribution, which is negative operating cost, from planned contribution.
10. **Why separate revenue and profit?** Revenue counts the payment. Profit depends on fuel, tolls, waiting and other expenses. The planner models only selected variable costs.
11. **What optimizer is used?** OR-Tools CP-SAT selects one feasible route per truck and prevents duplicate assignments.
12. **How is optimality reported?** Only `optimal` has a proof for the full modeled search. `feasible_restricted`, `feasible_time_limited` and `best_found_greedy` are unproven.
13. **What is the fallback?** Try shipments in descending standalone incremental benefit and retain feasible improvements.
14. **Does the current solver support full VRP?** It solves bounded multi-vehicle pickup and delivery with windows. Restricted searches cannot prove a global optimum.
15. **How are pickup-before-delivery rules enforced?** The route planner rejects delivery stops that appear before pickup.
16. **How is occupancy displayed?** Every simulated route stop records weight and volume occupancy.
17. **What happens if weight passes but volume fails?** The load fails because weight and volume must both fit.
18. **What database is authoritative?** PostgreSQL stores Compose reservations. SQLite supports stand-alone development.
19. **Why is Redis not authoritative?** Redis supports throttling. Allocation is committed to PostgreSQL.
20. **How is double booking reduced?** Lock the trip, vehicle and shipment, validate the combined route and enforce one active booking per shipment.
21. **What is an idempotency key?** The client sends a unique Idempotency-Key header for a booking. Repeating that request returns the existing booking. Reusing the key for another shipment conflicts.
22. **What are booking states?** Requested, accepted, confirmed, pickup pending, cargo picked up, in transit, delivered, completed, cancelled, expired and disputed.
23. **Are arbitrary status transitions allowed?** No. The server enforces the permitted transitions for the current role.
24. **How are passwords stored?** The server uses Argon2 through passlib when available. A PBKDF2 implementation covers the dependency-free path.
25. **How are tokens signed?** HMAC-signed, expiring bearer tokens with role claims.
26. **How is RBAC enforced?** FastAPI dependencies verify the token and allowed role before protected operations.
27. **How are documents protected?** Type and size validation, unique private storage names and owner-scoped metadata.
28. **Are documents public?** No. File access requires an authorized API request.
29. **How does tracking work?** A token in the first WebSocket frame authenticates a trip subscription. Each snapshot rechecks permission and consent.
30. **Are simulated GPS points real?** No. The interface marks simulated events explicitly.
31. **How are emissions calculated?** Kilometres divided by mileage multiplied by a configurable kg/litre factor.
32. **Does every loaded trip reduce emissions?** No. A diversion can increase fuel consumption. The current model assumes constant mileage per vehicle.
33. **What is the forecast baseline?** Chronological historical average over synthetic records.
34. **Which ML models are trained?** Random Forest and XGBoost, compared against the baseline.
35. **How is data leakage avoided?** Training data precedes testing data chronologically.
36. **What metrics are recorded?** MAE and RMSE, plus dataset metadata.
37. **Can synthetic accuracy be claimed as market accuracy?** No. The results describe the generated dataset only.
38. **How is pricing explained?** A cost baseline adds fuel, handling, maintenance, demand and urgency multipliers.
39. **What is fraud detection?** Explainable rules flag outlier prices and weights for human review.
40. **Does a fraud flag prove fraud?** No.
41. **How does the frontend handle API failure?** It shows an error state and preserves navigation.
42. **How does mobile support work?** Navigation scrolls horizontally and load controls wrap onto a second row.
43. **What languages are represented?** English, Telugu and Hindi selectors are provided for core navigation labels.
44. **How does voice input behave?** Browser speech recognition can navigate between supported screens. Users confirm operational changes manually.
45. **What is the deployment shape?** A modular monolith with React, FastAPI, PostgreSQL/PostGIS and Redis.
46. **Why not microservices?** The project needs a coherent local demo and avoids early operational overhead.
47. **How is the project tested?** Pytest, Vitest, build checks, API smoke tests and a benchmark runner.
48. **What does CI run?** The workflow defines SQLite and PostgreSQL tests, coverage, a Vite build, Vitest and Playwright. Local runs provide the current evidence.
49. **What are the main limitations?** Synthetic data, bounded search, no truck-certified routes and limited operational load testing.
50. **What is the next engineering step?** Calibrate costs and travel times on consented observations before a pilot.

## Search and optimization — backend/app/fleet_optimization.py, plan, sequences and replay

51. **Why use a set for onboard IDs?** Membership and removal are fast. A missing ID makes a delivery invalid.
52. **Why also track delivered IDs?** An empty onboard set alone would allow a second pickup of the same shipment.
53. **What is a route column?** One vehicle's entire feasible stop order, with its shipment IDs and benefit.
54. **Why generate pickup and delivery together?** Inserting pickup earlier than delivery builds precedence into each candidate.
55. **How many legal orders precede capacity checks?** For n distinct pairs, (2n)! divided by 2^n. Each pair removes half of the permutations.
56. **Why keep one order per subset?** At a constant positive distance rate the shortest feasible order earns the most for the same freight.
57. **What invalidates that simplification?** Waiting charges or different tolls could make a longer route cheaper.
58. **How does CP-SAT represent a choice?** A Boolean variable is one if its complete route is chosen.
59. **Why exactly one per truck?** Each trip must still reach its destination. An empty option represents declining optional loads.
60. **Why at most one per shipment?** Two vehicles cannot earn revenue from the same delivery.
61. **Why multiply the objective by 100?** CP-SAT can compare integer paise without fractional coefficients.
62. **What makes the solution restricted?** Some subsets or stop orders were omitted. A master solver proof then covers only the generated choices.
63. **What happens on timeout?** Keep a validated incumbent and report its limited proof status.
64. **Why test with two competing vehicles?** Independent recommendations can assign both the same profitable shipment.
65. **Which small oracle is used?** test_exhaustive enumerates assignments and event permutations and compares the best benefit.
66. **What does a zero-second budget test?** The deterministic fallback works even without a CP-SAT answer.
67. **How can capacity be reused?** Deliver a load before picking up the next one. The freed space becomes available immediately.
68. **How does waiting work?** If arrival precedes a window, move the service time to its opening before checking the deadline.
69. **Why replay a route?** An assignment alone cannot show when a vehicle exceeded its capacity.
70. **How does a dimension check differ from packing?** Each supplied dimension must fit a fixed vehicle axis. Combined 3D placement is unresolved.

## Geography — backend/app/routing.py, Network.leg and request

71. **What is an edge in this planner?** A movement between two coordinates carrying a distance and a duration.
72. **Why can an OSRM matrix be asymmetric?** A direction restriction can change the path in reverse.
73. **Why use a matrix?** A candidate evaluator can reuse a leg across many possible sequences.
74. **How does cache invalidation work?** A five-minute time bucket changes the key and an LRU limit bounds entries.
75. **Why avoid mixing providers?** Using different models for the baseline and detour biases incremental cost.
76. **What could PostGIS add?** An indexed geography search could reject faraway pickups before requesting a road matrix.

## Transactions — backend/app/main.py, booking and expire, backend/tests/test_hardening.py

77. **Why take a vehicle lock in addition to a trip lock?** Two distinct plans can claim the same truck during overlapping hours.
78. **What does the partial unique index allow?** Cancelled and expired rows remain as history while a shipment can be offered again.
79. **What if two keys refer to the same shipment?** Different keys do not bypass the availability check or unique index.
80. **Why expire a reservation?** A request awaiting acceptance must eventually release capacity.
81. **What if the key is reused for another load?** The API returns a conflict because the stored booking differs.
82. **How is a race test synchronized?** Two spawned processes wait at a barrier, then submit separate transactions.
83. **Why keep SQLite tests too?** They exercise the laptop workflow quickly while PostgreSQL verifies actual row locking.
84. **What is a migration revision?** A named schema step recorded by Alembic so an upgrade can resume at the right version.
85. **Why avoid deleting the old database?** Fresh tables would hide errors when adding columns to populated data.

## Access and UI — backend/app/main.py, current_user and tracking_socket, frontend/src/main.tsx

86. **How does FastAPI inject a user?** A dependency validates the bearer token and loads the current account.
87. **Why reject privileged registration?** Client input cannot be trusted to grant management permissions.
88. **How is refresh replay limited?** Lock and revoke the matching refresh session before committing its replacement.
89. **Does signing conceal a token payload?** No. Keep private data out of the payload and use TLS in transit.
90. **Why use generated document paths?** The user file name cannot choose a location on the server.
91. **Why check a file signature?** It catches some mismatched file types. It cannot guarantee harmless content.
92. **Why avoid WebSocket query tokens?** Request URLs may be recorded in access logs.
93. **How does revocation reach an open browser?** The next snapshot checks consent again and terminates unauthorized subscriptions.
94. **What happens when React changes trips?** The keyed component unmounts, closes its socket and starts with fresh local state.
95. **Why number dashboard requests?** A slow response from a prior selection should not replace newer records.

## Learning — backend/app/ml/train_forecast.py, train and main.history

96. **Why include zero-demand days?** Training only on active days estimates a conditional average that exaggerates everyday demand.
97. **How is the date split chosen?** The final fifth of calendar dates forms the holdout across all known cities.
98. **Why learn the city vocabulary on training dates?** Otherwise future-only categories would influence preprocessing.
99. **What does RMSE penalize?** Squaring errors gives large misses more influence than MAE does.
100. **What if the mean beats XGBoost?** Use the mean as the reference and investigate signal quality before deploying a more complex model.
101. **What does the CSV digest verify?** The bytes accepted during confirmation match the reviewed upload. It cannot verify truth.

## Deployment and experiments — backend/entrypoint.sh, .github/workflows/ci.yml and benchmarks/run_benchmark.py

102. **Why separate readiness and liveness?** A running process may still lack a usable database connection.
103. **How does the container start safely?** The entrypoint exits on migration failure before launching Uvicorn.
104. **Why distinguish CI and local evidence?** A workflow file describes intended checks. Only an actual run provides results.
105. **What would you scale first?** Measure route generation time by workload, then isolate expensive solves in a bounded worker queue.
106. **Why report a runtime distribution?** A median describes a typical run and a maximum reveals slow cases hidden by the mean.
107. **What is distance-weighted utilization?** Sum loaded tonne-kilometres and divide by the available tonne-kilometres over every route.
108. **Can fewer empty kilometres raise emissions?** Yes. Extra detours can increase total fuel consumption even when more kilometres carry freight.
