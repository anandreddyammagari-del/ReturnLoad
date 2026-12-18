import { describe, expect, it } from "vitest";
import { bookingAction, csvCell } from "./logic";
describe("role-aware booking controls", () => {
  it("separates shipper acceptance from carrier confirmation", () => {
    expect(bookingAction("requested", "truck_owner")).toBeNull();
    expect(bookingAction("requested", "shipper")).toBe("accepted");
    expect(bookingAction("accepted", "shipper")).toBeNull();
    expect(bookingAction("accepted", "truck_owner")).toBe("confirmed");
  });
  it("prevents progress from terminal states", () => {
    for (const state of ["completed", "cancelled", "expired"])
      expect(bookingAction(state, "admin")).toBeNull();
  });
});
it("quotes embedded delimiters and neutralizes formula-like text without altering numbers", () => {
  expect(csvCell('a,"b"')).toBe('"a,""b"""');
  expect(csvCell("  =1+2")).toBe('"\'  =1+2"');
  expect(csvCell(-2)).toBe('"-2"');
});
