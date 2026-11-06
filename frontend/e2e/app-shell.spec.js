import { test, expect } from "@playwright/test";

test("student can navigate to the Study Plan", async ({ page }) => {
  await page.goto("/");

  await expect(page.getByRole("link", { name: "TimeWise" })).toBeVisible();

  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("link", { name: "Study Plan" })
    .click();

  await expect(
    page.getByRole("heading", { name: "Priority / Study Plan" }),
  ).toBeVisible();

  await expect(page).toHaveURL(/#\/study-plan$/);
});

test("mobile navigation opens and closes correctly", async ({ page }) => {
  await page.setViewportSize({
    width: 375,
    height: 812,
  });

  await page.goto("/");

  await page.getByRole("button", { name: "Menu" }).click();

  await expect(page.getByRole("button", { name: "Close" })).toHaveAttribute(
    "aria-expanded",
    "true",
  );

  await page
    .getByRole("navigation", { name: "Main navigation" })
    .getByRole("link", { name: "Study Plan" })
    .click();

  await expect(
    page.getByRole("heading", { name: "Priority / Study Plan" }),
  ).toBeVisible();

  await expect(page.getByRole("button", { name: "Menu" })).toHaveAttribute(
    "aria-expanded",
    "false",
  );
});
