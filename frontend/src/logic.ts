// The server owns eligibility and scoring. Keep only presentation helpers here.
export function bookingAction(status: string, role: string) {
  const events: Record<string, string> = {
    requested: "accepted",
    accepted: "confirmed",
    confirmed: "pickup_pending",
    pickup_pending: "cargo_picked_up",
    cargo_picked_up: "in_transit",
    in_transit: "delivered",
    delivered: "completed",
  };
  const next = events[status];
  if (!next) return null;
  const responsible = ["accepted", "completed"].includes(next)
    ? "shipper"
    : "truck_owner";
  return [responsible, "admin", "fleet_manager"].includes(role) ? next : null;
}

export function csvCell(value: unknown) {
  const content =
    typeof value === "string" && /^\s*[=+@-]/.test(value)
      ? "'" + value
      : String(value);
  return '"' + content.replaceAll('"', '""') + '"';
}
