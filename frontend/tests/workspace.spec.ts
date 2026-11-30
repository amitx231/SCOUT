import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Sign in to Scout" })).toBeVisible();
  await page.getByRole("button", { name: "Open local demo" }).click();
  await expect(page.getByRole("heading", { name: "Welcome back, Alex" })).toBeVisible();
});

test("reads a report and jumps to its exact transcript evidence", async ({ page, isMobile }) => {
  await expect(page.getByRole("button", { name: /Total candidates/ })).toBeVisible();
  if (isMobile) await page.getByRole("button", { name: "Open navigation" }).click();
  await page.getByRole("link", { name: "Interview Reports" }).click();
  await page.getByRole("button", { name: "Priya Sharma" }).click();
  await expect(page.getByRole("heading", { name: "Priya Sharma" })).toBeVisible();
  await expect(page.getByText(/Rubric v1 · Simulation/)).toBeVisible();
  const evidence = page.getByRole("button", { name: /Segment 4/ }).first();
  await evidence.click();
  await expect(page.getByRole("heading", { name: "Interview transcript" })).toBeVisible();
  await expect(page.locator("#segment-4")).toBeFocused();
  const exportFile = page.waitForEvent("download");
  await page.getByRole("button", { name: "CSV", exact: true }).click();
  expect((await exportFile).suggestedFilename()).toMatch(/^scout-.*\.csv$/);
});

test("supports the creation modal, keyboard Escape, search and dark theme", async ({ page }) => {
  await page.getByRole("button", { name: "New campaign" }).click();
  const dialog = page.getByRole("dialog", { name: "New campaign" });
  await expect(dialog.getByRole("textbox", { name: "Job title" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).not.toBeVisible();
  await page.getByRole("button", { name: "Switch to dark mode" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await expect(page.locator("body")).toHaveCSS("background-color", "rgb(13, 17, 23)");
  await expect(page.locator("aside")).toHaveCSS("background-color", "rgb(22, 27, 34)");
  await page.keyboard.press("Control+k");
  await page.getByPlaceholder("Find a page, candidate, or campaign…").fill("Vikram");
  await page.getByRole("button", { name: /Vikram Rao/ }).click();
  await expect(page.getByRole("heading", { name: "Vikram Rao" })).toBeVisible();
  await page.getByRole("button", { name: "Resume", exact: true }).click();
  await expect(page.getByText("fictional-resume.docx")).toBeVisible();
});
