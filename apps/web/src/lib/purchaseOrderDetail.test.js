import test from "node:test";
import assert from "node:assert/strict";

import { hasLineCost, purchaseOrderTotals, receivedLineCost } from "./purchaseOrderDetail.js";

const lines = [
  { quantity: 2, received_quantity: 2, unit_cost: "1200.00" },
  { quantity: 1, received_quantity: 1, unit_cost: "1280.79" },
];

test("a recorded cost is the received unit's cost basis", () => {
  assert.equal(hasLineCost(lines[0]), true);
  assert.equal(receivedLineCost({ quantity: 3, received_quantity: 2, unit_cost: "10.50" }), 21);
});

test("a line with no cost is not treated as free", () => {
  assert.equal(hasLineCost({ unit_cost: null }), false);
  assert.equal(hasLineCost({ unit_cost: "" }), false);
  assert.equal(receivedLineCost({ received_quantity: 2, unit_cost: null }), null);
});

test("a zero cost is a real cost", () => {
  assert.equal(hasLineCost({ unit_cost: "0.00" }), true);
  assert.equal(receivedLineCost({ received_quantity: 2, unit_cost: "0.00" }), 0);
});

test("totals separate ordered units from what actually arrived", () => {
  const totals = purchaseOrderTotals([
    { quantity: 5, received_quantity: 3, unit_cost: "2.00" },
    { quantity: 1, received_quantity: 1, unit_cost: "10.00" },
  ]);
  assert.equal(totals.orderedUnits, 6);
  assert.equal(totals.receivedUnits, 4);
  assert.equal(totals.orderValue, 20);
  assert.equal(totals.receivedValue, 16);
  assert.equal(totals.anyCost, true);
  assert.equal(totals.missingCost, false);
});

test("an order with no costs shows no value and flags the missing basis", () => {
  const totals = purchaseOrderTotals([
    { quantity: 1, received_quantity: 1, unit_cost: null },
    { quantity: 2, received_quantity: 0, unit_cost: "" },
  ]);
  assert.equal(totals.anyCost, false);
  assert.equal(totals.missingCost, true);
  assert.equal(totals.orderValue, 0);
  assert.equal(totals.receivedValue, 0);
});

test("an empty or missing item list is empty, not a crash", () => {
  const empty = purchaseOrderTotals();
  assert.equal(empty.orderedUnits, 0);
  assert.equal(empty.receivedUnits, 0);
  assert.equal(empty.anyCost, false);
  assert.equal(empty.missingCost, false);
  assert.deepEqual(purchaseOrderTotals([]), empty);
});
