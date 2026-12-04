import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test("the builder runs the eval bench and reads the per-document results", async ({ page }) => {
  await loginAs(page, "Builder");
  await page.getByRole("link", { name: "Eval bench" }).click();
  await expect(page.getByTestId("eval-table")).toBeVisible();
  await page.getByRole("button", { name: "Run evaluation" }).click();
  await expect(page).toHaveURL(/\/evals\/\d+$/);
  await expect(page.getByTestId("per-field")).toContainText("totalAmount");
  await expect(page.getByTestId("eval-rows").getByRole("row")).toHaveCount(21); // header + 20 invoices
});

test("the builder publishes a new template version", async ({ page }) => {
  await loginAs(page, "Builder");
  await page.getByRole("link", { name: "Templates" }).click();
  await expect(page.getByRole("heading", { name: "Extraction templates" })).toBeVisible();
  await page
    .getByRole("main")
    .getByRole("link", { name: /Supplier invoice/ })
    .click();
  await page.getByPlaceholder(/version note/).fill("Raise the review threshold for the e2e test");
  await page.getByRole("button", { name: /Publish version/ }).click();
  await expect(page.getByText("Raise the review threshold for the e2e test")).toBeVisible();
});

test("a reviewer cannot edit templates", async ({ page }) => {
  await loginAs(page, "Reviewer");
  await page.getByRole("link", { name: "Templates" }).click();
  await expect(page.getByRole("heading", { name: "Extraction templates" })).toBeVisible();
  await page
    .getByRole("main")
    .getByRole("link", { name: /Supplier invoice/ })
    .click();
  await expect(page.getByTestId("template-fields")).toBeVisible();
  await expect(page.getByRole("button", { name: /Publish version/ })).toHaveCount(0);
});
