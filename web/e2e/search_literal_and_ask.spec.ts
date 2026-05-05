import { test, expect } from "@playwright/test";

test.describe("Search literal and ask", () => {
  test("search page loads with mode toggle", async ({ page }) => {
    await page.goto("/search");

    // Should show mode toggles
    await expect(page.getByText("Literal")).toBeVisible();
    await expect(page.getByText("Ask")).toBeVisible();

    // Should show search input
    await expect(
      page.getByPlaceholder("Search entities, documents, events...")
    ).toBeVisible();
  });

  test("switches between literal and ask modes", async ({ page }) => {
    await page.goto("/search");

    // Click Ask mode
    await page.getByText("Ask").click();
    await expect(
      page.getByPlaceholder("Ask a question about the archive...")
    ).toBeVisible();

    // Switch back
    await page.getByText("Literal").click();
    await expect(
      page.getByPlaceholder("Search entities, documents, events...")
    ).toBeVisible();
  });
});
