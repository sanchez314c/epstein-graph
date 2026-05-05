import { test, expect } from "@playwright/test";

test.describe("Hypothesis flow", () => {
  test("hypothesis page loads with entity picker", async ({ page }) => {
    await page.goto("/hypothesis");

    await expect(page).toHaveURL(/\/hypothesis/);
    await expect(page.getByText("Select Entities")).toBeVisible();
    await expect(
      page.getByPlaceholder("Search entities to add...")
    ).toBeVisible();
  });

  test("generate button disabled with < 2 entities", async ({ page }) => {
    await page.goto("/hypothesis");

    const button = page.getByText("Generate Hypotheses");
    await expect(button).toBeDisabled();
  });
});
