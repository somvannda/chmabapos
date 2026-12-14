import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Rendering is not available in this suite, so pin the wiring that lets a
// mistyped receipt cost be corrected. Before this, the purchase-order detail
// was read-only: the only way to restate a unit cost was the API.
const reading = (relative) => readFileSync(new URL(relative, import.meta.url), "utf8").replace(/\r\n/g, "\n");
const apiSource = reading("../api.js");
const purchasing = reading("../features/purchasing.jsx");
const catalog = reading("../features/catalog.jsx");
const detailModal = purchasing.slice(
  purchasing.indexOf("function PurchaseOrderDetailModal"),
  purchasing.indexOf("function LivePurchasingView"),
);

test("purchase order: the client can restate a received line's cost", () => {
  assert.match(apiSource, /correctPurchaseLineCost:\s*\(token, storeId, id, body\) => request\(`\/purchases\/\$\{id\}\/lines\/cost`/, "api.js must expose the cost-correction endpoint");
});

test("purchase order detail: a received line offers a cost correction", () => {
  assert.match(detailModal, /api\.correctPurchaseLineCost\(token, storeId, order\.id/, "the detail modal must post the corrected cost");
  assert.match(detailModal, /received > 0 && token && storeId/, "only a line with received units can carry a cost to correct");
  assert.match(detailModal, /unit_cost: Number\(value\)/, "the corrected figure must be sent to the API");
});

test("purchase order detail: a correction refreshes the units and the list", () => {
  assert.match(detailModal, /await loadSerials\(\)/, "the unit chips must re-read their cost after a correction");
  assert.match(detailModal, /await onChanged\?\.\(updated\)/, "the order list must refresh after a correction");
});

test("serials: an in-stock unit's receipt cost is editable", () => {
  assert.match(catalog, /cost_price: Number\(value\)/, "the serial modal must send the corrected unit cost");
  assert.match(catalog, /costEdit === serial\.id/, "the row must switch into a cost editor");
});
