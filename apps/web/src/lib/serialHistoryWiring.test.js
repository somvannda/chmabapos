import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const reading = (relative) => readFileSync(new URL(relative, import.meta.url), "utf8").replace(/\r\n/g, "\n");
const apiSource = reading("../api.js");
const catalog = reading("../features/catalog.jsx");

test("serial drawer: loads linked repair orders and claims from the serial detail", () => {
  assert.match(apiSource, /serialDetail:\s*\(token, serialId\) => request\(`\/serials\/\$\{serialId\}`, \{ token \}\)/, "api.js must expose the serial detail");
  assert.match(catalog, /api\.serialDetail\(token, serial\.id\)/, "the product serials drawer must load the detail");
  assert.match(catalog, /api\.serialDetail\(token, serialId\)/, "the find-a-serial drawer must load the detail");
  assert.match(catalog, /detail\.service_tickets/, "the detail must carry the unit's service tickets");
  assert.match(catalog, /detail\.repair_orders/, "the detail must carry the unit's repair orders");
  assert.match(catalog, /detail\.warranty_claims/, "the detail must carry the unit's warranty claims");
  assert.match(catalog, /Repair orders/, "the service panel must list linked repair orders");
  assert.match(catalog, /Warranty claims/, "the service panel must list linked warranty claims");
});
