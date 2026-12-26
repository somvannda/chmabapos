import { test, expect } from "@playwright/test";

const API = "http://127.0.0.1:8001/api/v1";

async function call(request, method, path, { token, data } = {}) {
  const response = await request[method](`${API}${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {}, data });
  if (!response.ok()) throw new Error(`${path} -> ${response.status()} ${await response.text()}`);
  return response.json();
}

// The first ten minutes decide whether a shop stays, so the whole path is driven
// here: a new owner is walked from Overview to a paid sale without help.
test("a new owner is guided to the first sale, one tap at a time", async ({ page, request }) => {
  const email = `e2e-setup-${Date.now()}@example.com`;
  const registered = await call(request, "post", "/auth/register", { data: { email, full_name: "Setup Owner", password: "strong-password" } });
  await call(request, "post", "/auth/verify-email", { data: { token: registered.dev_verification_token } });
  const { access_token: token } = await call(request, "post", "/auth/login", { data: { email, password: "strong-password" } });
  await call(request, "post", "/workspaces/setup", { token, data: { company_name: "Setup Shop", store_name: "Main", country: "Cambodia", currency_code: "USD", vertical: "coffee", plan_code: "free", store_count_band: "1", team_size_band: "1" } });
  await page.addInitScript((value) => localStorage.setItem("chmaba.access_token", value), token);

  await page.goto(`/${email.split("@")[0]}/dashboard`);
  const guide = page.getByRole("region", { name: "Let's get your shop ready" });
  await expect(guide.getByText("0 of 4 done")).toBeVisible();

  await guide.getByRole("button", { name: "Start this step" }).click();
  const coach = page.locator("[data-coach-overlay][lang]");
  await expect(coach).toContainText("Tap any product");
  await page.locator('[data-coach="pos-product"]').first().click();
  await expect(coach).toContainText("Press Charge");
  await page.getByRole("button", { name: /^Charge/ }).click();
  await expect(coach).toContainText("press Complete sale");
  await page.getByRole("button", { name: "Complete sale" }).click();
  await expect(coach).toContainText("Done: Ring up your first sale");
  await expect(coach).toContainText("Add your menu items");

  // On a phone the card must not sit on a screen it has nothing to say about.
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(coach).toBeHidden();
  await expect(page.locator("[data-coach-pill]")).toBeVisible();
  await page.locator("[data-coach-pill]").click();
  await expect(coach).toContainText("Press Add product");
  await page.locator('[data-coach="catalog-add-product"]').click();
  await expect(coach).toContainText("Type the product name");
  const cardBox = await coach.boundingBox();
  const field = await page.locator('[data-coach="product-form"] input[name="name"]').boundingBox();
  expect(cardBox.y > field.y + field.height || cardBox.y + cardBox.height < field.y).toBe(true);
  await page.reload();
  await page.setViewportSize({ width: 1280, height: 800 });

  // Khmer applies to the steps, and hiding the guide keeps a way back to it.
  await page.getByRole("button", { name: "Overview" }).first().click();
  await expect(guide.getByText("1 of 4 done")).toBeVisible();
  await guide.getByRole("button", { name: "ខ្មែរ" }).click();
  await expect(page.getByRole("heading", { name: "តោះរៀបចំហាងរបស់អ្នក" })).toBeVisible();
  await page.getByRole("button", { name: "លាក់សិន" }).click();
  await page.getByRole("button", { name: /បន្តការរៀបចំ/ }).click();
  await expect(page.getByRole("heading", { name: "តោះរៀបចំហាងរបស់អ្នក" })).toBeVisible();
});
