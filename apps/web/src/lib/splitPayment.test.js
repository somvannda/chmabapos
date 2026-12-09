import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Guards a real report: a sale paid with cash + KHQR showed the full order
// total above a QR that only charged the KHQR part, and the receipt printed
// only the combined total. Both surfaces must break the payment down instead.
const sales = readFileSync(
  new URL("../features/sales.jsx", import.meta.url),
  "utf8",
).replace(/\r\n/g, "\n");
const workspace = readFileSync(
  new URL("../features/workspace.jsx", import.meta.url),
  "utf8",
).replace(/\r\n/g, "\n");
const display = readFileSync(
  new URL("../features/display.jsx", import.meta.url),
  "utf8",
).replace(/\r\n/g, "\n");
const receipts = readFileSync(
  new URL("../features/receipts.jsx", import.meta.url),
  "utf8",
).replace(/\r\n/g, "\n");

test("customer display: the QR amount is the KHQR tender, not the order total", () => {
  assert.match(
    sales,
    /payment: pendingPayment \? \{[\s\S]*?amount: Number\(pendingPayment\.amount\) \|\| chargeTotal[\s\S]*?settled: pendingPayment\.settled \|\| \[\]/,
    "the published payment amount must come from the pending KHQR row",
  );
});

test("customer display: settled tenders stay beside the pending payment", () => {
  assert.match(
    workspace,
    /const settled = \(order\.tenders \|\| \[\]\)[\s\S]*?method !== "khqr"[\s\S]*?setPendingPayment\(due \? \{ \.\.\.due, settled \} : null\)/,
    "createOrder must hand the already-paid cash / store-credit tenders to the display",
  );
});

test("customer display: the payment panel explains a split sale", () => {
  assert.match(
    display,
    /Pay this amount by KHQR[\s\S]*?Order total[\s\S]*?KHQR now/,
    "the display must label the QR amount and show the rest as already paid",
  );
});

test("receipts: both templates print the tenders of a split payment", () => {
  const professional = receipts.slice(
    receipts.indexOf("function ProfessionalSection"),
    receipts.indexOf("function ClassicSection"),
  );
  const classic = receipts.slice(receipts.indexOf("function ClassicSection"));
  assert.match(
    receipts,
    /function paymentTenders\(order\)[\s\S]*?kind === "payment"/,
    "the receipt needs the payment tenders, not the change tender",
  );
  assert.match(professional, /splits\.length > 1[\s\S]*?paymentMethodLabel/, "the professional template must print a split breakdown");
  assert.match(classic, /splits\.length > 1[\s\S]*?paymentMethodLabel/, "the classic template must print a split breakdown");
});
