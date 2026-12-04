import { expect, test } from "@playwright/test";
import { loginAs } from "./helpers";

test("login page shows the API status and demo roles", async ({ page }) => {
  await page.goto("/login");
  await expect(page.getByTestId("api-status")).toContainText("API online");
  await expect(page.getByRole("button", { name: /Log in as Builder/ })).toBeVisible();
  await expect(page.getByRole("button", { name: /Log in as Reviewer/ })).toBeVisible();
});

test("a wrong password is refused", async ({ page }) => {
  await page.goto("/login");
  await page.getByPlaceholder("Email").fill("builder@nordhafen.example");
  await page.getByPlaceholder("Password").fill("wrong-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("Incorrect email or password")).toBeVisible();
});

test("protected pages redirect to login after logout", async ({ page }) => {
  await loginAs(page, "Builder");
  await expect(page.getByTestId("current-user")).toContainText("Lena Hartmann");
  await page.getByRole("button", { name: "Log out" }).click();
  await expect(page).toHaveURL(/\/login$/);
  await page.goto("/review");
  await expect(page).toHaveURL(/\/login$/);
});
