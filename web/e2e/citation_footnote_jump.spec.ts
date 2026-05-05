import { test, expect } from "@playwright/test";

test.describe("Citation footnote jump", () => {
  test("landing page loads with ethics notice", async ({ page }) => {
    await page.goto("/");

    await expect(page.getByText("The Epstein Archive")).toBeVisible();
    await expect(
      page.getByText(/Every claim in this archive cites its source/)
    ).toBeVisible();
  });

  test("navigation links work", async ({ page }) => {
    await page.goto("/");

    // Check nav buttons are visible
    await expect(page.getByText("GRAPH")).toBeVisible();
    await expect(page.getByText("TIMELINE")).toBeVisible();
    await expect(page.getByText("MAP")).toBeVisible();
    await expect(page.getByText("DOCS")).toBeVisible();

    // Click graph nav
    await page.getByText("GRAPH").click();
    await expect(page).toHaveURL(/\/graph/);
  });
});
