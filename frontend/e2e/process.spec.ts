import path from "node:path";
import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

const SAMPLES = path.join(__dirname, "..", "..", "backend", "app", "samples");

test("inbox lists seeded documents and the BPMN view counts them", async ({ page }) => {
  await loginAs(page, "Reviewer");
  await expect(page.getByTestId("documents-table").getByRole("row")).toHaveCount(17); // header + 16 documents
  await page.getByRole("link", { name: "Process (BPMN)" }).click();
  await expect(page.locator(".idp-count").first()).toBeVisible();
});

test("processing a sample shows fields, confidence and the path through the process", async ({ page }) => {
  await loginAs(page, "Reviewer");
  await page.getByTestId("sample-list").getByRole("button", { name: "Process" }).first().click();
  await expect(page).toHaveURL(/\/documents\/\d+$/);
  await expect(page.getByTestId("field-table")).toContainText("invoiceNumber");
  await expect(page.getByTestId("bpmn-diagram").locator(".djs-element.idp-passed").first()).toBeVisible();
  await expect(page.getByText("idpResult")).toBeVisible();
});

test("an uploaded PDF goes through extraction", async ({ page }) => {
  await loginAs(page, "Reviewer");
  await page.getByTestId("upload-input").setInputFiles(path.join(SAMPLES, "inv-18-thames.pdf"));
  await expect(page).toHaveURL(/\/documents\/\d+$/);
  await expect(page.getByRole("heading", { name: "inv-18-thames.pdf" })).toBeVisible();
  await expect(page.getByTestId("field-table")).toBeVisible();
});

test("a reviewer corrects a field and approves the task", async ({ page }) => {
  await loginAs(page, "Reviewer");
  await page.getByRole("link", { name: /Review tasks/ }).click();
  await page.getByTestId("task-table").getByRole("link").first().click();
  await expect(page).toHaveURL(/\/review\/\d+$/);
  await page.getByLabel(/purchaseOrderNumber/).fill("PO-E2E-1");
  await page.getByRole("button", { name: "Approve and book" }).click();
  await expect(page).toHaveURL(/\/documents\/\d+$/);
  await expect(page.getByText("Booked after review").first()).toBeVisible();
  await expect(page.getByText(/approved by Jonas Weber/i)).toBeVisible();
});
