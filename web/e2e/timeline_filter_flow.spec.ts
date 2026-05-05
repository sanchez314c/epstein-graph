import { test, expect } from "@playwright/test";

test.describe("Timeline filter flow", () => {
  test("timeline page loads with filters", async ({ page }) => {
    await page.goto("/timeline");

    await expect(page).toHaveURL(/\/timeline/);
    await expect(page.getByText("Filters")).toBeVisible();
    await expect(page.getByText("Reset Filters")).toBeVisible();
  });

  test("date range inputs are present", async ({ page }) => {
    await page.goto("/timeline");

    const dateInputs = page.locator('input[type="date"]');
    await expect(dateInputs).toHaveCount(2);
  });
});
