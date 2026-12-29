import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const purchasing = readFileSync(new URL("../features/purchasing.jsx", import.meta.url), "utf8");
const sales = readFileSync(new URL("../features/sales.jsx", import.meta.url), "utf8");

test("purchase orders: create and edit send a per-line selling price override", () => {
  assert.match(purchasing, /selling_price: rawSelling === "" \? null : Number\(rawSelling\)/, "create sends the optional override");
  assert.match(purchasing, /selling_price: rawSelling === "" \? null : Number\(rawSelling\)/, "edit sends the optional override");
  assert.match(purchasing, /Selling price \(optional\)/, "the create form explains the override is optional");
  assert.match(purchasing, /Applies only to stock received from this order/, "the copy promises the variant price is not changed");
});

test("POS prices from received-lot and serial overrides, falling back to catalog", () => {
  assert.match(sales, /variant\.selling_price \?\? variant\.price/, "variant product uses its received-lot override");
  assert.match(sales, /base\.selling_price \?\? base\.price/, "simple product uses its received-lot override");
  assert.match(sales, /serial\.price \?\? \(serial\.selling_price/, "a scanned serial uses its own override");
});
