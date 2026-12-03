import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Rendering is not available in this suite, so pin the create-order wiring that
// decides whether a unit cost reaches the API. A supplier chosen after typing a
// cost used to reset the field and drop the value, which left received serials
// uncosted and every sale on weighted average.
const source = readFileSync(new URL("../features/purchasing.jsx", import.meta.url), "utf8").replace(/\r\n/g, "\n");
const createModal = source.slice(
  source.indexOf("function PurchaseOrderCreateModal"),
  source.indexOf("function LiveSuppliersView"),
);

test("purchase order: the supplier is chosen before the cost it can prefill", () => {
  assert.ok(createModal.indexOf(">Supplier</span>") > 0, "the form must have a supplier field");
  assert.ok(
    createModal.indexOf(">Supplier</span>") < createModal.indexOf('label="Unit cost"'),
    "supplier must come before unit cost so its quote can prefill the field",
  );
});

test("purchase order: changing the supplier does not erase a typed cost", () => {
  assert.match(
    createModal,
    /onChange=\{\(v\) => setForm\(\{ \.\.\.form, supplier_id: v \}\)\}/,
    "supplier change must only update the supplier",
  );
  assert.doesNotMatch(
    createModal,
    /supplier_id: v \}\);[^}]*setCostEdited/,
    "supplier change must not reset the manual-cost flag",
  );
});

test("purchase order: the unit cost is sent with the line", () => {
  assert.match(
    createModal,
    /unit_cost: form\.unit_cost === "" \? null : Number\(form\.unit_cost\)/,
    "the create request must carry the cost the user entered",
  );
});

test("purchase order: serialized stock cannot be ordered without a unit cost", () => {
  assert.match(createModal, /const costMissing = tracksSerials && String\(form\.unit_cost\)\.trim\(\) === ""/);
  assert.match(createModal, /Enter the unit cost for serialized stock/);
  assert.match(createModal, /disabled=\{busy \|\| !form\.product_id \|\| !\(Number\(form\.quantity\) > 0\) \|\| costMissing\}/);
});

test("receive: a serialized line sends the unit cost with every unit", () => {
  const receiveModal = source.slice(
    source.indexOf("function ReceivePurchaseModal"),
    source.indexOf("function LivePurchasingView"),
  );
  assert.match(receiveModal, /unit_cost: unitCost/, "each serial must carry the received unit cost");
  assert.match(receiveModal, /Enter the unit cost for \$\{row\.name\}/);
});
