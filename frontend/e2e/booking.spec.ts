import { test, expect } from "@playwright/test";

test("role handoff, consent, delivery and reports", async ({ page }) => {
  test.skip(
    !process.env.E2E_DISPOSABLE,
    "Run against disposable test data via verify-browser.ps1",
  );
  test.setTimeout(60000);
  page.on("dialog", (d) => d.accept());
  const go = async (name: string) =>
    page.getByRole("navigation").getByText(name, { exact: true }).click();
  const change = async (role: string) => {
    await page.getByLabel("Demo role").selectOption(role);
    await expect(
      page.getByText(
        role === "shipper" ? "Shipment desk" : "Return trip planner",
        { exact: true },
      ),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", {
        name:
          role === "shipper"
            ? "Post freight shipment"
            : "Recommended return loads",
      }),
    ).toBeVisible();
  };
  const name = "Sealed crates " + Date.now();
  const row = page
    .locator(".record")
    .filter({ hasText: name })
    .filter({ has: page.locator("b", { hasText: name }) });
  const action = (name: string) =>
    row.getByRole("button", { name, exact: true }).click();
  await page.goto(process.env.E2E_WEB_URL || "http://127.0.0.1:5173", {
    waitUntil: "domcontentloaded",
  });
  await expect(page.getByText("Recommended return loads")).toBeVisible();
  await change("shipper");
  await page.getByLabel("Shipment title").fill(name);
  await page.getByRole("button", { name: "Post shipment" }).click();
  await expect(page.getByText("Shipment posted.")).toBeVisible();
  await change("truck_owner");
  await go("Return loads");
  await page.getByLabel("Find freight").fill(name);
  await page.getByRole("button", { name: "Select", exact: true }).click();
  await page.getByText("Plan selected route").click();
  await expect(page.locator(".itinerary")).toContainText(name);
  await page.getByText("Request booking").click();
  await expect(page.getByText(/Booking requests created/)).toBeVisible();
  await change("shipper");
  await go("Bookings");
  await action("Accept");
  await expect(row).toContainText("accepted");
  await page.getByText("Preview email").first().click();
  await expect(page.getByText(/Local email preview/)).toBeVisible();
  await change("truck_owner");
  await go("Bookings");
  await action("confirmed");
  await expect(row).toContainText("confirmed");
  await go("Live tracking");
  await page.getByRole("button", { name: "Enable sharing" }).click();
  await page.getByText("Send simulated location").click();
  await expect(page.getByText(/Latest · Simulated/)).toBeVisible({
    timeout: 8000,
  });
  await change("shipper");
  await go("Bookings");
  await action("Track trip");
  await expect(page.getByText(/Latest · Simulated/)).toBeVisible();
  await change("truck_owner");
  await go("Live tracking");
  await page.getByText("Revoke", { exact: true }).click();
  await expect(page.getByText("Revoked", { exact: true })).toBeVisible();
  await go("Bookings");
  for (const next of [
    "pickup pending",
    "cargo picked up",
    "in transit",
    "delivered",
  ])
    await action(next);
  await expect(row.locator("small")).toContainText("delivered");
  await change("shipper");
  await go("Bookings");
  await action("completed");
  await expect(row).toContainText("completed");
  await change("truck_owner");
  await go("Bookings");
  await action("Issue GST invoice");
  await expect(page.getByText(/GST invoice INV-/)).toBeVisible();
  await change("shipper");
  await go("Reports");
  await expect(page.getByText(/Freight invoices/)).toBeVisible();
  await page.getByRole("button", { name: "Mark paid" }).first().click();
  await expect(page.getByText("paid", { exact: false }).first()).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByText("Earnings CSV").click();
  expect((await download).suggestedFilename()).toBe("earnings.csv");
  await expect(page.getByText("₹2,500", { exact: true }).first()).toBeVisible();
  const pdf = await page.pdf({ format: "A4" });
  expect(pdf.subarray(0, 4).toString()).toBe("%PDF");
});
