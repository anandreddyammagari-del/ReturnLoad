import React, { useState } from "react";

type Stop = {
  shipment_id: string;
  kind: "pickup" | "delivery";
  city: string;
  arrival: string;
  occupancy_tonnes: number;
  occupancy_m3: number;
  leg_km: number;
};
type Route = {
  trip_id: string;
  stops: Stop[];
  arrival: string;
  distance_km: number;
  detour_km: number;
  benefit: number;
  duration_hours: number;
};
type Titles = Record<string, string>;

const money = (amount: number) =>
  amount.toLocaleString("en-IN", {
    style: "currency",
    currency: "INR",
    maximumFractionDigits: 2,
  });
const eta = (iso: string) =>
  new Date(iso).toLocaleString("en-IN", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });

export function Itinerary({ route, titles }: { route: Route; titles: Titles }) {
  return (
    <section className="itinerary">
      <h4>
        {route.distance_km.toFixed(1)} km · {route.duration_hours.toFixed(1)}{" "}
        hours · {route.detour_km.toFixed(1)} km detour
      </h4>
      <ol>
        {route.stops.map((a) => (
          <li key={a.shipment_id + a.kind}>
            <time>{eta(a.arrival)}</time>
            <span>
              <strong>
                {a.kind === "pickup" ? "Collect" : "Deliver"} · {a.city}
              </strong>
              <small>
                {titles[a.shipment_id] || "Load " + a.shipment_id.slice(0, 6)} ·{" "}
                {a.leg_km.toFixed(1)} km from last stop
              </small>
            </span>
            <span>
              {a.occupancy_tonnes} t / {a.occupancy_m3} m³
              <small>On board after stop</small>
            </span>
          </li>
        ))}
      </ol>
      <p>
        Destination by {eta(route.arrival)} · estimated benefit over empty
        return {money(route.benefit)}
      </p>
    </section>
  );
}

export function PlanDetails({ plans }: { plans: any }) {
  const [reference, setReference] = useState("greedy");
  const best = plans.optimized,
    delta = plans[reference].difference_to_optimized;
  const titles: Titles = best.shipment_titles;
  const list = (keys: string[]) =>
    keys.map((key) => titles[key] || key).join(", ") || "None";
  return (
    <>
      <h4>Why this combination?</h4>
      <label>
        Compare route selection with{" "}
        <select
          value={reference}
          onChange={(e) => setReference(e.target.value)}
        >
          <option value="greedy">Greedy profitability</option>
          <option value="first">First feasible</option>
          <option value="empty">Existing commitments only</option>
        </select>
      </label>
      <p>
        Additional benefit over {reference} {money(delta.benefit_inr)}. Revenue
        changes by {money(delta.revenue_inr)} and variable costs by{" "}
        {money(delta.expense_inr)}.
      </p>
      <p>
        Distance change {delta.km} km · capacity use {delta.utilization_points}{" "}
        percentage points · emissions {delta.co2_kg} kg CO₂ change.
      </p>
      {delta.added.length + delta.removed.length > 0 ? (
        <>
          <p>
            <b>Added</b> · {list(delta.added)}
          </p>
          <p>
            <b>Removed</b> · {list(delta.removed)}
          </p>
        </>
      ) : (
        <p>Both strategies serve the same loads.</p>
      )}
      <p>
        <b>Unassigned</b> · {list(best.unassigned_shipment_ids)}
      </p>
      {best.requires_reassignment.length > 0 && (
        <p role="status">
          The unavailable truck had commitments for{" "}
          {list(best.requires_reassignment)}. Reassignment requires explicit
          approval outside this preview.
        </p>
      )}
      <p>
        {best.warning}{" "}
        {best.optimality === "ortools_proven"
          ? "Optimal within this model."
          : "The search did not prove optimality."}
      </p>
      {best.routes.map((r: Route) => (
        <details className="trip-details" open key={r.trip_id}>
          <summary>
            Trip {r.trip_id.slice(0, 6)} · {r.stops.length} stops
          </summary>
          <Itinerary route={r} titles={titles} />
        </details>
      ))}
    </>
  );
}
