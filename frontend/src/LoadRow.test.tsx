import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { LoadRow } from "./LoadRow";
const r = {
  shipment: {
    title: "Crates",
    id: "a",
    weight_tonnes: 2,
    volume_m3: 3,
    price_inr: 4500,
    pickup_city: "Vijayawada",
    delivery_city: "Hyderabad",
  },
  feasible: false,
  reasons: ["Pickup deadline missed"],
  score: 0,
  detour_km: null,
  expected_contribution_inr: 0,
};
it("renders rejected freight with a reason and disabled selection", () => {
  const html = renderToStaticMarkup(
    <LoadRow r={r} i={0} onSelect={() => {}} />,
  );
  expect(html).toContain('disabled=""');
  expect(html).toContain("Pickup deadline missed");
});
it("keeps read-only overview free of inactive buttons", () => {
  expect(
    renderToStaticMarkup(<LoadRow r={{ ...r, feasible: true }} i={0} />),
  ).not.toContain("<button");
});
it("renders constraint breakdown chips and revenue details", () => {
  const html = renderToStaticMarkup(
    <LoadRow
      r={{
        ...r,
        feasible: true,
        estimated_revenue_inr: 4500,
        estimated_expense_inr: 350,
        expected_contribution_inr: 4150,
        route_compatibility: 92.5,
        arrival: "2026-12-20T12:00:00Z",
        remaining_tonnes: 8,
        remaining_m3: 30,
        constraint_checks: { weight: true, volume: true, cargo_type: false },
      }}
      i={0}
    />,
  );
  expect(html).toContain("✓ weight");
  expect(html).toContain("✗ cargo type");
  expect(html).toContain("92.5%");
});
