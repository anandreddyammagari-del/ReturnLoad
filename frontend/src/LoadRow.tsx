import React from "react";
export type Rec = {
  shipment: {
    id: string;
    title: string;
    cargo_type?: string;
    weight_tonnes: number;
    volume_m3: number;
    pickup_city: string;
    delivery_city: string;
    price_inr: number;
  };
  feasible: boolean;
  score: number;
  route_compatibility?: number;
  detour_km: number | null;
  arrival?: string | null;
  warning?: string;
  attribution?: string;
  remaining_tonnes?: number | null;
  remaining_m3?: number | null;
  estimated_revenue_inr?: number;
  estimated_expense_inr?: number | null;
  expected_contribution_inr: number | null;
  constraint_checks?: Record<string, boolean>;
  reasons: string[];
};
export function LoadRow({
  r,
  i,
  onSelect,
  selected,
}: {
  r: Rec;
  i: number;
  onSelect?: (r: Rec) => void;
  selected?: boolean;
}) {
  const checks = Object.entries(r.constraint_checks || {});
  return (
    <div
      className={
        "load " + (!r.feasible ? "disabled" : "") + (selected ? " chosen" : "")
      }
    >
      <div className="rank">{String(i + 1).padStart(2, "0")}</div>
      <div className="load-main">
        <b>{r.shipment.title}</b>
        <span>
          {r.shipment.pickup_city} → {r.shipment.delivery_city} ·{" "}
          {r.shipment.weight_tonnes} t · {r.shipment.volume_m3} m³
          {r.shipment.cargo_type ? ` · ${r.shipment.cargo_type}` : ""}
        </span>
        <small>{r.reasons.join(" · ")}</small>
        {(r.feasible || checks.length > 0) && (
          <details>
            <summary>
              {r.feasible ? "Delivery, costs & constraints" : "Constraint breakdown"}
            </summary>
            {r.feasible && r.arrival && (
              <small>
                Est. arrival {new Date(r.arrival).toLocaleString()} · Revenue ₹
                {(r.estimated_revenue_inr ?? r.shipment.price_inr).toLocaleString()} ·
                Incremental cost ₹{r.estimated_expense_inr ?? "—"} · Incremental
                contribution ₹{r.expected_contribution_inr ?? "—"} · Route fit{" "}
                {r.route_compatibility ?? "—"}% · Free capacity{" "}
                {r.remaining_tonnes?.toFixed(2)} t / {r.remaining_m3?.toFixed(2)} m³
              </small>
            )}
            {checks.length > 0 && (
              <div className="check-chips">
                {checks.map(([name, ok]) => (
                  <span
                    key={name}
                    className={"check-chip " + (ok ? "ok" : "fail")}
                  >
                    {ok ? "✓" : "✗"} {name.replaceAll("_", " ")}
                  </span>
                ))}
              </div>
            )}
            {r.warning && <small>{r.warning}</small>}
          </details>
        )}
      </div>
      <div className="score">
        <strong>{r.feasible ? r.score : "—"}</strong>
        <span>score</span>
      </div>
      <div className="money">
        <b>₹{r.shipment.price_inr.toLocaleString()}</b>
        <span>
          {r.feasible
            ? Math.round(r.detour_km ?? 0) + " km extra"
            : "Ineligible"}
        </span>
      </div>
      {onSelect && (
        <button
          className="select"
          disabled={!r.feasible}
          onClick={() => onSelect?.(r)}
        >
          {selected ? "Selected" : r.feasible ? "Select" : "Rejected"}
        </button>
      )}
    </div>
  );
}
