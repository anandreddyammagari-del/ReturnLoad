# Demonstrate ReturnLoad

All sample users, loads, payments, positions and training records are synthetic. This workflow creates local demo transactions. No dispatch or payment occurs. Start with [Quick start](../QUICK_START.md).

| Role | Development email | Purpose |
|---|---|---|
| Truck owner | owner@returnload.local | Standard and refrigerated return trips |
| Shipper | shipper@returnload.local | Post freight and review requests |
| Administrator | admin@returnload.local | Cross-fleet review and health |
| Second operator | corridor@returnload.local | Refrigerated truck with confirmed booking |
| Second business | foods@returnload.local | Dairy shipment and tracking example |

The local password is `demo123`. The role selector covers the first three accounts. Use Sign in / register for the others.

1. Select an upcoming Vijayawada → Hyderabad trip. The owner’s Demo Cold 1 is a good choice while it is upcoming and unbooked. Recheck the selected trip after changing roles. If the saved departures have passed, use Fleet operations to create a new trip for tomorrow morning. Choose a different truck if an existing reservation overlaps.
2. Switch to Shipper. Post a uniquely named general shipment of 1 tonne, 2 m³ and ₹2,500. Use Vijayawada and Hyderabad. Set pickup deadline at least two hours after departure, and delivery the next day.
3. Switch to Truck owner. Choose the trip and open Return loads. Search for the shipment. Compare it with incompatible refrigeration requirements, the missed pickup or the Chennai diversion. Reasons depend on current records.
4. Select the load and plan the route. Show arrival times and on-board capacity. Explain why a truck already returning should not be charged for its entire journey again.
5. Request booking. As Shipper accept it under Bookings. As Truck owner confirm. The shipment is now unavailable to a second carrier.
6. As owner enable sharing under Live tracking and send a simulated point. As shipper use Track trip in Bookings. As owner revoke access. The simulated point is not real GPS.
7. As owner advance through pickup pending, cargo picked up, in transit and delivered. As shipper mark completed. Inspect the earnings report and download its CSV.
8. As owner open Reports. Compare plans and save the baseline. Change fuel price, availability or delay and run again. Review added and removed loads, expenses and solver status.
9. Inspect the benchmark cases, then Demand & impact. Show that the greedy strategy ran faster and that the historical average had lower forecast error.
10. As administrator inspect Trust & health. Finish with the limitations on simulated data, truck restrictions and bounded search.

To rehearse without editing the saved records, run the isolated [browser checks](TEST_REPORT.md).
