import { test, expect } from "@playwright/test";
const url = process.env.E2E_WEB_URL || "http://127.0.0.1:5173";
for (const width of [390, 1440]) {
  test("dashboard workflows " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const failures: string[] = [];
    page.on("pageerror", (e) => failures.push(e.message));
    await page.goto(url, { waitUntil: "domcontentloaded" });
    await expect(page.getByText("Recommended return loads")).toBeVisible();
    const lang = page.getByLabel("Language");
    await lang.selectOption("hi");
    await expect(page.getByText("अवलोकन")).toBeVisible();
    await lang.selectOption("te");
    await expect(page.getByText("సారాంశం")).toBeVisible();
    await lang.selectOption("en");
    for (const [name, heading] of Object.entries({
      "Fleet operations": "Register a vehicle",
      "Return loads": "All recommended freight",
      Shipments: "Post freight shipment",
      Bookings: "Bookings and status transitions",
      "Earnings calculator": "Earnings calculator",
      Reports: "What-if comparison",
      "Demand & impact": "Demand forecast evaluation",
      "Live tracking": "Location sharing",
    })) {
      await page.getByRole("navigation").getByText(name).click();
      await expect(
        page.getByRole("heading", { name: heading, exact: true }),
      ).toBeVisible();
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
        name,
      ).toBeLessThanOrEqual(width + 1);
      if (name === "Return loads") {
        await expect(page.getByRole("button", { name: "Apply weights" })).toBeVisible();
        await page
          .getByRole("button", { name: "Select", exact: true })
          .first()
          .click();
        await page.getByText("Plan selected route").click();
        await expect(page.locator(".leaflet-container")).toBeVisible();
      }
      if (name === "Demand & impact") {
        await page.getByRole("button", { name: "Run demand prediction" }).click();
        await expect(page.getByText(/predicted daily shipments/i)).toBeVisible();
      }
      if (name === "Reports") {
        await page.getByText("Compare plans").click();
        await expect(page.getByText(/Additional benefit/)).toBeVisible({
          timeout: 10000,
        });
      }
    }
    await page.getByLabel("Demo role").selectOption("shipper");
    await expect(
      page.getByRole("button", { name: "Post shipment", exact: true }),
    ).toBeEnabled();
    await page.getByLabel("Demo role").selectOption("admin");
    await page.getByText("Trust & health").click();
    await expect(page.getByText("Review queue", { exact: true })).toBeVisible();
    expect(failures).toEqual([]);
  });
}
test("API outage is visible", async ({ page }) => {
  await page.route("**/api/v1/auth/login", (r) => r.abort());
  await page.goto(url, { waitUntil: "domcontentloaded" });
  await expect(page.getByRole("alert")).toContainText("Demo unavailable");
});
