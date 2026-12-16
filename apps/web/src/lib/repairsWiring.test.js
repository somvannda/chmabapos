import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Rendering is unavailable in this suite, so pin the wiring that makes a repair
// job reachable: the API helpers, the lifecycle actions and the workspace mount.
const reading = (relative) => readFileSync(new URL(relative, import.meta.url), "utf8").replace(/\r\n/g, "\n");
const apiSource = reading("../api.js");
const repairs = reading("../features/repairs.jsx");
const workspace = reading("../features/workspace.jsx");
const roleViews = reading("./roleViews.js");
const routing = reading("../routing.js");

test("repairs: the client exposes the job endpoints", () => {
  assert.match(apiSource, /repairOrders:\s*\(token, storeId, params = \{\}\)/, "api.js must list repair orders");
  assert.match(apiSource, /repairOrder:\s*\(token, storeId, id\)/, "api.js must load one job");
  assert.match(apiSource, /createRepairOrder:\s*\(token, storeId, body\)/, "api.js must open a job");
  assert.match(apiSource, /updateRepairOrder:\s*\(token, storeId, id, body\)/, "api.js must edit a job");
  assert.match(apiSource, /addRepairOrderLine:\s*\(token, storeId, id, body\)/, "api.js must add quote lines");
  assert.match(apiSource, /removeRepairOrderLine:\s*\(token, storeId, id, lineId\)/, "api.js must remove quote lines");
  assert.match(apiSource, /repairOrderAction:\s*\(token, storeId, id, action, body = \{\}\)/, "api.js must run a status action");
});

test("repairs: the drawer offers the full lifecycle", () => {
  for (const action of ["quote", "approve", "decline", "start", "ready", "cancel"]) {
    assert.match(repairs, new RegExp(`act\\("${action}"`), `the drawer must offer ${action}`);
  }
  assert.match(repairs, /repairOrderAction\(token, storeId, job\.id, "collect"/, "collection must create the invoice");
  assert.match(repairs, /labour_product_id: labourId \|\| null/, "collection must name the labour service product");
  assert.match(repairs, /payment_method: collectMethod/, "collection must send a payment method");
  assert.match(repairs, /api\.addRepairOrderLine\(token, storeId, job\.id/, "a line must be addable");
  assert.match(repairs, /api\.removeRepairOrderLine\(token, storeId, job\.id/, "a line must be removable");
  assert.match(repairs, /linesEditable/, "lines must be locked once approved");
  assert.match(repairs, /api\.createRepairOrder\(token, storeId, body\)/, "intake must open a job");
});

test("repairs: serialised parts pick and send a unit serial", () => {
  assert.match(repairs, /serial_number: needsSerial \? serialNumber : null/, "a serialised part line must send its serial");
  assert.match(repairs, /api\.productSerials\(token, storeId, line\.product_id, \{ status: "in_stock" \}\)/, "the picker must list in-stock serials");
  assert.match(repairs, /item\.serial_number/, "a line must show its serial");
});

test("repairs: KHQR collection shows a QR and waits for settlement", () => {
  assert.match(repairs, /import \{ QRCodeSVG \} from "qrcode\.react"/, "the pending QR must render");
  assert.match(repairs, /<option value="khqr">KHQR<\/option>/, "KHQR must be offered at collection");
  assert.match(repairs, /awaitingQr/, "a pending QR invoice keeps the panel open");
  assert.match(repairs, /api\.order\(token, storeId, job\.order_id\)/, "the linked invoice must be polled");
});

test("repairs: a shop-owned job returns its unit to stock", () => {
  const catalog = reading("../features/catalog.jsx");
  assert.match(repairs, /job\.shop_owned/, "the drawer must recognise a shop-owned job");
  assert.match(repairs, /act\("return-to-stock"/, "a shop-owned job must return the unit to stock");
  assert.match(repairs, /returned_to_stock: \{ label: "Back in stock"/, "the terminal status must render");
  assert.match(catalog, /repair_consumed: "Consumed by repair"/, "stock history must label consumption");
});

test("repairs: an open job closes as warranty by linking a claim", () => {
  assert.match(repairs, /api\.warrantyClaims\(token, storeId\)/, "the drawer must load warranty claims");
  assert.match(repairs, /act\("warranty", "Repair closed as warranty work", \{ claim_id: warrantyClaimId \}\)/, "the drawer must link the selected claim");
  assert.match(repairs, /warranty: \{ label: "Warranty"/, "the warranty status must render");
});

test("repairs: a high-value quote queues a manager approval", () => {
  const settings = reading("../features/settings.jsx");
  assert.match(repairs, /result\?\.status === "pending_approval"/, "the drawer must detect a queued approval");
  assert.match(repairs, /Quote sent for manager approval/, "the queued approval must be reported");
  assert.match(repairs, /api\.repairOrder\(token, storeId, job\.id\)/, "the job must be reloaded after queuing");
  assert.match(settings, /key: "repair_quote"/, "the approval policy table must expose repair quotes");
});

test("repairs: mounted, routed and reachable by the counter roles", () => {
  assert.match(workspace, /import \{ LiveRepairsView \} from "\.\/repairs"/, "the workspace must import the view");
  assert.match(workspace, /repairs: <LiveRepairsView/, "the view must be mounted");
  assert.match(workspace, /\{ id: "repairs", label: "Repairs"/, "the sidebar must offer Repairs");
  assert.match(roleViews, /repairs: \["owner", "manager", "inventory_manager", "cashier"\]/, "the counter roles must reach repairs");
  assert.match(roleViews, /repairs: "repairs\.view"/, "a custom role needs the repair permission");
  assert.match(routing, /repairs: "repairs"/, "the view must round-trip through the URL");
});

test("repairs: the customer status link is public and wired", () => {
  const app = reading("../App.jsx");
  const statusPage = reading("../features/repairStatus.jsx");
  assert.match(apiSource, /publicRepairStatus:\s*\(repairToken\)/, "api.js must read the public repair status");
  assert.match(routing, /parts\[0\] === "repair"/, "the /repair/<token> path must parse");
  assert.match(app, /initialRoute\.kind === "repair" \? "repair"/, "the app must open the repair screen");
  assert.match(app, /<RepairStatusPage token=/, "the app must render the status page");
  assert.match(statusPage, /api\.publicRepairStatus\(token\)/, "the page must load the public status");
  assert.match(statusPage, /Ready for collection/, "the page must show the collection step");
});
