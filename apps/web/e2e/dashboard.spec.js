import { test, expect } from "@playwright/test";

const API = "http://127.0.0.1:8001/api/v1";

function sanitizeUsername(email) {
  return (email.split("@")[0] || "user").toLowerCase().trim().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "") || "user";
}

async function call(request, method, path, { token, storeId, data } = {}) {
  const headers = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (storeId) headers["X-Store-ID"] = storeId;
  const response = await request[method](`${API}${path}`, { headers, data });
  if (!response.ok()) throw new Error(`${method.toUpperCase()} ${path} -> ${response.status()} ${await response.text()}`);
  return response.status() === 204 ? null : response.json();
}

test.describe("Overview dashboard", () => {
  let token;
  let storeId;
  let username;

  test.beforeAll(async ({ request }) => {
    const email = `e2e-dash-${Date.now()}@example.com`;
    const password = "strong-password";
    const registered = await call(request, "post", "/auth/register", { data: { email, full_name: "E2E Owner", password } });
    await call(request, "post", "/auth/verify-email", { data: { token: registered.dev_verification_token } });
    const login = await call(request, "post", "/auth/login", { data: { email, password } });
    token = login.access_token;
    const workspace = await call(request, "post", "/workspaces/setup", {
      token,
      data: { company_name: "E2E Store", store_name: "Main Counter", country: "Cambodia", currency_code: "USD", plan_code: "free" },
    });
    storeId = workspace.store.id;
    username = sanitizeUsername(email);
    // One product so the inventory-derived panels have data to shape.
    await call(request, "post", "/products", { token, storeId, data: { name: "E2E Overview Item", sku: `E2E-OV-${Date.now()}`, price: "12.50", cost_price: "5.00", track_inventory: true, opening_stock: "40", reorder_point: 5 } });
  });

  test.beforeEach(async ({ page }) => {
    await page.addInitScript(([key, value]) => window.localStorage.setItem(key, value), ["chmaba.access_token", token]);
  });

  test("renders the real overview sections without crashing", async ({ page }) => {
    await page.goto(`/${username}/dashboard`);

    await expect(page.getByRole("heading", { name: /Good (morning|afternoon|evening), E2E/ })).toBeVisible();
    await expect(page.getByText(/Live workspace/).first()).toBeVisible();

    // Period selector defaults to Today.
    await expect(page.getByRole("button", { name: "Today" })).toBeVisible();

    // KPI cards backed by the report summary.
    for (const label of ["Net sales", "Transactions", "Average order", "Items sold"]) {
      await expect(page.getByText(label, { exact: true })).toBeVisible();
    }

    // Data panels.
    await expect(page.getByRole("heading", { name: "Sales trend" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Needs attention" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Recent transactions" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Top products" })).toBeVisible();

    // A fresh workspace has no paid orders yet.
    await expect(page.getByText(/No paid orders today yet\./)).toBeVisible();

    // The setup checklist moved out of the Overview; it lives in the floating coach.
    await expect(page.getByText("Finish setting up")).toHaveCount(0);
    await expect(page.getByText("Page could not render")).toHaveCount(0);
  });

  test("switching the period keeps the overview rendering", async ({ page }) => {
    await page.goto(`/${username}/dashboard`);

    await page.getByRole("button", { name: "Today" }).click();
    await page.getByRole("option", { name: "Last 7 days" }).click();

    await expect(page.getByRole("button", { name: "Last 7 days" })).toBeVisible();
    await expect(page.getByText(/happening at your store/)).toContainText("last 7 days");
    await expect(page.getByText("Page could not render")).toHaveCount(0);
  });

  // A missing import only fails when its page renders, so the build stays green
  // while the page is down. Open every page instead.
  test("every workspace page renders", async ({ page }) => {
    test.setTimeout(120000);
    for (const view of ["pos", "orders", "customers", "catalog", "categories", "inventory", "repairs", "expenses", "bills", "reports", "team", "activity", "billing", "settings", "help", "support"]) {
      await page.goto(`/${username}/${view}`);
      await expect(page.getByRole("button", { name: "Sign out" }).first(), `${view} should render`).toBeAttached();
      await expect(page.getByText("Page could not render"), `${view} should not crash`).toHaveCount(0);
    }
  });

  test("the inventory page lists healthy stock, not only low stock", async ({ page }) => {
    await page.goto(`/${username}/inventory`);
    await expect(page.getByRole("row", { name: /E2E Overview Item/ })).toContainText("40");
  });

  test("a new category can be used in the product form without a reload", async ({ page }) => {
    await page.goto(`/${username}/categories`);
    await page.getByRole("button", { name: "Add category" }).click();
    await page.getByLabel("Name").last().fill("Frappe");
    await page.getByRole("button", { name: "Add category" }).last().click();
    await expect(page.getByRole("row", { name: /Frappe/ })).toBeVisible();
    await page.locator("aside").getByRole("button", { name: "Products" }).click();
    await page.locator('[data-coach="catalog-add-product"]').click();
    await page.locator("label", { hasText: "Category" }).getByRole("button").click();
    await expect(page.getByRole("option", { name: "Frappe" })).toBeVisible();
  });

  test("a made-to-order item can be sold without any stock", async ({ page, request }) => {
    await call(request, "post", "/products", { token, storeId, data: { name: "E2E Fresh Juice", sku: `E2E-JU-${Date.now()}`, price: "3.00", track_inventory: false } });
    await page.goto(`/${username}/pos`);
    await page.getByRole("button", { name: /E2E Fresh Juice/ }).click();
    await page.getByRole("button", { name: /^Charge/ }).click();
    await page.getByRole("button", { name: "Complete sale" }).click();
    await expect(page.getByText(/completed/)).toBeVisible();
  });

  test("searching does not repeat a product's sizes on the register", async ({ page, request }) => {
    const shirt = await call(request, "post", "/products", { token, storeId, data: { name: "E2E Shirt", sku: `E2E-SH-${Date.now()}`, price: "9.00" } });
    await call(request, "put", `/products/${shirt.id}/variants`, { token, storeId, data: { variants: ["S", "M", "L"].map((name) => ({ name, sku: `${shirt.sku}-${name}`, price: "9.00", opening_stock: "5" })) } });
    await page.goto(`/${username}/pos`);
    const sizes = page.locator('[data-coach="pos-product"]', { hasText: "E2E Shirt" });
    await expect(sizes).toHaveCount(3);
    const search = page.getByPlaceholder(/Search or scan name/);
    await search.fill("no such product");
    await expect(sizes).toHaveCount(0);
    await search.fill("");
    await expect(sizes).toHaveCount(3);
  });
});
