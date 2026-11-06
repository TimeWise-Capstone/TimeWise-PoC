import { test, expect } from "@playwright/test";

test("Study Plan begins with no fabricated student tasks", async ({ page }) => {
  await page.goto("/#/study-plan");
  await expect(page.getByRole("heading", { name: "Priority / Study Plan" })).toBeVisible();
  await expect(page.getByText("No study plan generated yet.", { exact: false })).toBeVisible();
  await expect(page.getByText("Database Assignment")).toHaveCount(0);
  await expect(page.getByText("Cloud Economics Lab")).toHaveCount(0);
});

test("student can add and remove task, availability, and commitment fields", async ({ page }) => {
  await page.goto("/#/study-plan");
  await page.getByRole("button", { name: "Add Task" }).click();
  await page.getByRole("button", { name: "Add Availability" }).click();
  await page.getByRole("button", { name: "Add Commitment" }).click();

  await expect(page.getByRole("textbox", { name: "Task title" })).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Course" })).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Commitment title" })).toBeVisible();

  await page.getByRole("textbox", { name: "Task title" }).fill("Read chapter 4");
  await expect(page.getByRole("textbox", { name: "Task title" })).toHaveValue("Read chapter 4");

  await page.getByRole("button", { name: "Remove" }).nth(2).click();
  await expect(page.getByRole("textbox", { name: "Commitment title" })).toHaveCount(0);
});
