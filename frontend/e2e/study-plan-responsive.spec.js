import { test, expect } from "@playwright/test";

for (const width of [375, 768, 1440]) {
  test(`Study Plan fits a ${width}px viewport`, async ({ page }) => {
    await page.setViewportSize({
      width,
      height: 900,
    });

    await page.goto("/#/study-plan");

    await page.getByRole("button", { name: "Add Task" }).click();
    await page.getByRole("button", { name: "Add Availability" }).click();

    await expect(
      page.getByRole("heading", { name: "Priority / Study Plan" }),
    ).toBeVisible();

    await expect(
      page.getByRole("button", { name: "Generate Study Plan" }),
    ).toBeVisible();

    const dimensions = await page.evaluate(() => ({
      documentWidth: document.documentElement.scrollWidth,
      viewportWidth: document.documentElement.clientWidth,
    }));

    expect(dimensions.documentWidth).toBeLessThanOrEqual(
      dimensions.viewportWidth + 1,
    );
  });
}
