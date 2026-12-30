import test from "node:test";
import assert from "node:assert/strict";

import { applySerialSelectionsToCart, computeDiscount, effectiveSerialPrice, serialCandidatesFor, splitCartLineForSerials, enabledCompanyCurrencies, matchScan, normalizeScanTerm, roundMoney, storeTaxPercent, toggleOption, sellableStock } from "./posMath.js";

test("discount: percent mode multiplies the subtotal", () => {
  assert.equal(computeDiscount(600, "percent", "30"), 180);
});

test("discount: amount mode is a flat value, not a percentage", () => {
  assert.equal(computeDiscount(600, "amount", "30"), 30);
});

test("discount: amount mode clamps to the subtotal", () => {
  assert.equal(computeDiscount(600, "amount", "700"), 600);
});

test("discount: percent mode clamps at 100%", () => {
  assert.equal(computeDiscount(600, "percent", "150"), 600);
});

test("discount: blank or negative input is zero", () => {
  assert.equal(computeDiscount(480, "amount", ""), 0);
  assert.equal(computeDiscount(480, "percent", "-5"), 0);
});

test("serial candidates: keeps unattributed and matching units, drops other stores/variants", () => {
  const storeId = "store-1";
  const variantId = "variant-1";
  const rows = [
    { id: "a", store_id: storeId, variant_id: variantId },
    { id: "b", store_id: null, variant_id: null },
    { id: "c", store_id: "store-2", variant_id: variantId },
    { id: "d", store_id: storeId, variant_id: "variant-2" },
  ];
  assert.deepEqual(serialCandidatesFor(rows, { storeId, variantId }).map((row) => row.id), ["a", "b"]);
});

test("serial candidates: a non-variant line only accepts unattributed units", () => {
  const rows = [
    { id: "a", store_id: null, variant_id: null },
    { id: "b", store_id: null, variant_id: "variant-1" },
  ];
  assert.deepEqual(serialCandidatesFor(rows, { storeId: "store-1", variantId: null }).map((row) => row.id), ["a"]);
});

test("enabled currencies: only enabled rows are offered", () => {
  const rows = [
    { is_enabled: true, currency: { code: "USD" } },
    { is_enabled: false, currency: { code: "KHR" } },
    { is_enabled: true, currency: { code: "THB" } },
  ];
  assert.deepEqual(enabledCompanyCurrencies(rows).map((c) => c.code), ["USD", "THB"]);
});

test("scan match: normalizes case, spaces and non-strings", () => {
  assert.equal(normalizeScanTerm("  AbC-123 "), "abc-123");
  assert.equal(normalizeScanTerm(null), "");
  assert.equal(normalizeScanTerm(undefined), "");
});

test("scan match: a serial wins over a product with the same code", () => {
  const products = [{ sku: "SN-1", barcode: null, id: "p1" }];
  const serials = [{ id: "s1", serial_number: "SN-1", imei: null }];
  const match = matchScan("sn-1", { products, serials });
  assert.equal(match.kind, "serial");
  assert.equal(match.serial.id, "s1");
});

test("scan match: matches a product by SKU or barcode", () => {
  const products = [
    { id: "p1", sku: "SKU-1", barcode: "BC-1" },
    { id: "p2", sku: "SKU-2", barcode: "BC-2" },
  ];
  assert.equal(matchScan("SKU-2", { products }).product.id, "p2");
  assert.equal(matchScan(" bc-1 ", { products }).product.id, "p1");
});

test("scan match: matches a unit by IMEI", () => {
  const serials = [{ id: "s1", serial_number: "SN-1", imei: "356789012345678" }];
  const match = matchScan("356789012345678", { serials });
  assert.equal(match.kind, "serial");
  assert.equal(match.serial.id, "s1");
});

test("scan match: partial and blank terms do not resolve", () => {
  const products = [{ id: "p1", sku: "SKU-1", barcode: null }];
  assert.equal(matchScan("SKU", { products }), null);
  assert.equal(matchScan("", { products }), null);
  assert.equal(matchScan("   ", { products }), null);
});

test("money rounds half up like the API, not like toFixed", () => {
  // A $4.25 drink at 10%: the API charges 0.43 tax and 4.68 in total.
  assert.equal(roundMoney(4.25 * 10 / 100), 0.43);
  assert.equal(roundMoney(4.25 + roundMoney(4.25 * 10 / 100)), 4.68);
  // Every price to $50 against exact integer half-up rounding.
  for (let cents = 1; cents <= 5000; cents += 1) {
    assert.equal(roundMoney((cents / 100) * 10 / 100), Math.floor((cents + 5) / 10) / 100, `${cents}`);
  }
});

test("a zero tax rate stays zero", () => {
  assert.equal(storeTaxPercent(0), 0);
  assert.equal(storeTaxPercent("0.00"), 0);
  assert.equal(storeTaxPercent("7.5"), 7.5);
  assert.equal(storeTaxPercent(null), 10);
  assert.equal(storeTaxPercent(undefined), 10);
});

test("a choose-one modifier group swaps the option", () => {
  const milk = { max_select: 1, is_required: true };
  assert.deepEqual(toggleOption(["Whole milk"], "Oat milk", milk), ["Oat milk"]);
  assert.deepEqual(toggleOption(["Oat milk"], "Oat milk", milk), ["Oat milk"]);
  assert.deepEqual(toggleOption(["Syrup"], "Syrup", { max_select: 1, is_required: false }), []);
});

test("a multi-choice group stops at its limit", () => {
  const extras = { max_select: 2 };
  assert.deepEqual(toggleOption(["Syrup"], "Cream", extras), ["Syrup", "Cream"]);
  assert.deepEqual(toggleOption(["Syrup", "Cream"], "Shot", extras), ["Syrup", "Cream"]);
  assert.deepEqual(toggleOption(["Syrup", "Cream"], "Cream", extras), ["Syrup"]);
});

test("an untracked item has no stock limit, a tracked one does", () => {
  assert.equal(sellableStock({ track_inventory: false }, 0), undefined);
  assert.equal(sellableStock({ track_inventory: true }, 0), 0);
  assert.equal(sellableStock({}, 3), 3);
  // Serial units are always counted, whatever the flag says.
  assert.equal(sellableStock({ track_inventory: false, track_serials: true }, 0), 0);
});

test("effective serial price uses the unit override, then search price, then catalog", () => {
  assert.equal(effectiveSerialPrice({ selling_price: "2100.00" }, 1500), 2100);
  assert.equal(effectiveSerialPrice({ price: "1800.00" }, 1500), 1800);
  assert.equal(effectiveSerialPrice({ selling_price: null }, "1500.00"), 1500);
  assert.equal(effectiveSerialPrice({}, "1500.00"), 1500);
});

test("splitCartLineForSerials groups by price and reprices the line", () => {
  const entry = { id: "p1", lineKey: "p1:v1", price: 1500, catalog_price: 1500, quantity: 2, serials: [] };
  const candidates = [
    { serial_number: "A", selling_price: "1800.00" },
    { serial_number: "B", selling_price: "2100.00" },
  ];
  const lines = splitCartLineForSerials(entry, ["A", "B"], candidates);
  assert.equal(lines.length, 2);
  assert.deepEqual(lines.map((line) => ({ key: line.lineKey, price: line.price, serials: line.serials })), [
    { key: "p1:v1@1800.00", price: 1800, serials: ["A"] },
    { key: "p1:v1@2100.00", price: 2100, serials: ["B"] },
  ]);
  const same = splitCartLineForSerials(entry, ["A"], [{ serial_number: "A", selling_price: "1800.00" }, { serial_number: "B", selling_price: "1800.00" }]);
  assert.equal(same.length, 1);
  assert.equal(same[0].price, 1800);
  const restored = splitCartLineForSerials(entry, [], candidates);
  assert.equal(restored[0].price, 1500);
  assert.equal(restored[0].quantity, 2);
});

test("applySerialSelectionsToCart reprices only the pending lines", () => {
  const cart = [
    { id: "p1", lineKey: "p1:v1", price: 1500, catalog_price: 1500, quantity: 1, serials: [] },
    { id: "p2", lineKey: "p2:", price: 12, quantity: 1 },
  ];
  const lines = [{ lineKey: "p1:v1", candidates: [{ serial_number: "A", selling_price: "1800.00" }] }];
  const next = applySerialSelectionsToCart(cart, lines, { "p1:v1": ["A"] });
  assert.equal(next.length, 2);
  assert.equal(next[0].lineKey, "p1:v1@1800.00");
  assert.equal(next[0].price, 1800);
  assert.equal(next[1].lineKey, "p2:");
});
