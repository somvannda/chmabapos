import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Rendering is not available in this suite, so pin the wiring that makes vendor
// bills reachable and lets paying one land in the expense ledger.
const reading = (relative) => readFileSync(new URL(relative, import.meta.url), "utf8").replace(/\r\n/g, "\n");
const apiSource = reading("../api.js");
const bills = reading("../features/bills.jsx");
const workspace = reading("../features/workspace.jsx");
const roleViews = reading("./roleViews.js");
const routing = reading("../routing.js");

test("bills: the client exposes the bill and due-report endpoints", () => {
  assert.match(apiSource, /supplierBills:\s*\(token, storeId, params = \{\}\)/, "api.js must list bills");
  assert.match(apiSource, /createSupplierBill:\s*\(token, storeId, body\)/, "api.js must create a bill");
  assert.match(apiSource, /updateSupplierBill:\s*\(token, storeId, id, body\)/, "api.js must edit a bill");
  assert.match(apiSource, /paySupplierBill:\s*\(token, storeId, id, body\)/, "api.js must pay a bill");
  assert.match(apiSource, /voidSupplierBill:\s*\(token, storeId, id\)/, "api.js must void a bill");
  assert.match(apiSource, /billsDue:\s*\(token, storeId, params = \{\}\)/, "api.js must read the due report");
  assert.match(apiSource, /billsDueCsv:\s*\(token, storeId, params = \{\}\)/, "api.js must export the due report");
});

test("bills: the view records, pays, edits and voids through the API", () => {
  assert.match(bills, /api\.createSupplierBill\(token, storeId, \{/, "a new bill must post");
  assert.match(bills, /api\.paySupplierBill\(token, storeId, bill\.id, \{/, "paying must post the payment");
  assert.match(bills, /api\.updateSupplierBill\(token, storeId, bill\.id, \{/, "an open bill must be editable");
  assert.match(bills, /api\.voidSupplierBill\(token, storeId, target\.id\)/, "an open bill must be voidable");
  assert.match(bills, /Paying records a posted expense/, "the pay dialog must explain the ledger effect");
  assert.match(bills, /accrued in profit/, "the page must say unpaid bills are accrued in P&L");
  assert.match(bills, /api\.billsDueCsv\(token, storeId\)/, "the page must export the aging schedule");
});

test("bills: the view is mounted, routed and owner/manager only", () => {
  assert.match(workspace, /import \{ LiveBillsView \} from "\.\/bills"/, "the workspace must import the view");
  assert.match(workspace, /bills: <LiveBillsView/, "the view must be mounted");
  assert.match(workspace, /\{ id: "bills", label: "Bills"/, "the sidebar must offer Bills");
  assert.match(roleViews, /bills: \["owner", "manager"\]/, "cashiers must not read payables");
  assert.match(roleViews, /bills: "expenses\.view"/, "a custom role needs the expense permission");
  assert.match(routing, /bills: "bills"/, "the view must round-trip through the URL");
});
