import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// The re-intake banner is wiring rather than a rendered view: when a serial that
// was sold before comes back to the store, the cashier should see the original
// sale before recording the buyback. What these tests can pin is the lookup, the
// "sold" filter, and the fields the banner promises to show.
const read = (relative) => readFileSync(new URL(relative, import.meta.url), "utf8").replace(/\r\n/g, "\n");

const sales = read("../features/sales.jsx");

test("a serial typed into the trade-in form is looked up for a previous sale", () => {
  assert.match(sales, /api\.serialLookup\(token, \{ query: term \}\)/, "the modal must look the serial up");
  assert.match(sales, /const timer = setTimeout\([\s\S]*?\}, 400\);/, "the lookup is debounced while typing");
  assert.match(sales, /clearTimeout\(timer\)/, "the pending lookup is cancelled when the serial changes");
});

test("only a unit that was sold raises the banner", () => {
  assert.match(sales, /row\.status === "sold"/, "in-stock units must not be treated as a return");
  assert.match(sales, /setPreviousSale\(\(Array\.isArray\(rows\) \? rows : \[\]\)\.find/, "one matching sold serial drives the banner");
});

test("the banner carries the original sale, not just a warning", () => {
  assert.match(sales, /Previously sold unit/, "the banner has a heading");
  assert.match(sales, /formatDateTime\(previousSale\.sold_at\)/, "the original sale date is shown");
  assert.match(sales, /previousSale\.order_number/, "the original order is shown");
  assert.match(sales, /previousSale\.customer_name/, "the original customer is shown");
});
