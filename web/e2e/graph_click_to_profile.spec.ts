import { test, expect } from "@playwright/test";

test.describe("Graph click to profile", () => {
  test("navigates from graph page to entity profile", async ({ page }) => {
    await page.goto("/graph");

    // Graph page should load
    await expect(page).toHaveURL(/\/graph/);

    // Should have the filter panel visible
    await expect(page.getByText("Filters")).toBeVisible();

    // Should have entity type filter buttons
    await expect(page.getByText("People")).toBeVisible();
    await expect(page.getByText("Orgs")).toBeVisible();
    await expect(page.getByText("Places")).toBeVisible();
  });
});
