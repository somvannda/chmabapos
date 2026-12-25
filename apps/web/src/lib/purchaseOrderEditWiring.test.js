import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Rendering is not available in this suite, so pin the edit wiring: an open
// purchase order can change supplier, note and lines, while a received line
// keeps its quantity and cost basis until the explicit cost correction.
const reading = (relative) => readFileSync(new URL(relative, import.meta.url), "utf8").replace(/\r\n/g, "\n");
const apiSource = reading("../api.js");
const purchasing = reading("../features/purchasing.jsx");
const catalog = reading("../features/catalog.jsx");
const editModal = purchasing.slice(
  purchasing.indexOf("function PurchaseOrderEditModal"),
  purchasing.indexOf("function LiveSuppliersView"),
);
const livePurchasing = purchasing.slice(purchasing.indexOf("function LivePurchasingView"));

test("purchase order: the client can update an open order", () => {
  assert.match(apiSource, /updatePurchase:\s*\(token, storeId, id, body\) => request\(`\/purchases\/\$\{id\}`, \{ \.\.\.json\("PATCH", body\), token, storeId \}\)/, "api.js must expose the update endpoint");
});

test("purchase order edit: sends supplier, note and lines", () => {
  assert.match(editModal, /api\.updatePurchase\(token, storeId, order\.id/, "the edit modal must patch the order");
  assert.match(editModal, /supplier_id: form\.supplier_id \|\| null/);
  assert.match(editModal, /items,/, "line snapshot must be sent");
  assert.match(livePurchasing, /label="Edit order"/, "open order rows must offer Edit");
  assert.doesNotMatch(livePurchasing, /label="Edit order"[\s\S]{0,220}order\.status === "received"/, "received orders must not offer Edit");
});

test("purchase order edit: received units keep quantity and cost basis", () => {
  assert.match(editModal, /disabled=\{row\.received_quantity > 0\}/, "the cost of a received line is read-only in the edit form");
  assert.match(editModal, /quantity < row\.received_quantity/, "the edit form refuses dropping below received quantity");
  assert.match(editModal, /already received/, "the form explains why the line is constrained");
});

test("purchase order detail: explains cost correction leaves stock quantity unchanged", () => {
  assert.match(purchasing, /Stock quantity does not change/, "the detail note must say quantity is untouched");
  assert.match(purchasing, /title="Correct unit cost \(stock quantity unchanged\)"/);
});

test("supplier offers are removed from the catalogue UI", () => {
  assert.doesNotMatch(catalog, /SupplierOffersModal|Supplier offers|onSupplierOffers|productSupplierPrices/);
  assert.doesNotMatch(apiSource, /productSupplierPrices|setProductSupplierPrices/);
  assert.doesNotMatch(purchasing, /productSupplierPrices|suggestedUnitCost/);
});
