import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Guards a real regression: a KHQR can settle after the provider expired it.
// The till used to stop polling the moment it saw ``payment_expired``, clear
// the pending payment and leave the cart sitting there while Orders showed the
// sale as paid. Rendering is not available in this suite, so these static
// checks pin the watch behaviour and the recovery actions down.
const sales = readFileSync(
  new URL("../features/sales.jsx", import.meta.url),
  "utf8",
).replace(/\r\n/g, "\n");

test("late KHQR: an expired payment is still watched for a late settlement", () => {
  assert.match(
    sales,
    /if \(\["payment_expired", "payment_failed"\]\.includes\(order\.status\)\) \{\s*setPendingExpired\(true\)/,
    "expiry must mark the payment as expired instead of abandoning it",
  );
  assert.match(
    sales,
    /pendingWatchUntil\.current = Date\.now\(\) \+ 15 \* 60 \* 1000/,
    "the till must keep checking for the bounded late-payment window",
  );
  assert.match(
    sales,
    /setPendingWatchEnded\(true\)/,
    "the automatic watch must end cleanly and leave a manual check",
  );
  assert.doesNotMatch(
    sales,
    /else if \(\["payment_expired", "payment_failed", "cancelled"\]\.includes\(order\.status\)\) \{\s*window\.clearInterval/,
    "expiry must not stop polling and clear the pending payment",
  );
});

test("late KHQR: the expired modal offers check and an explicit start over", () => {
  assert.match(sales, /Check payment/, "the expired modal must offer a manual check");
  assert.match(sales, /onCheck=\{checkPendingPayment\}/, "the modal must be wired to the recheck handler");
  assert.match(sales, /onAbandon=\{abandonPendingPayment\}/, "the modal must be wired to the explicit abandon handler");
  assert.match(
    sales,
    /const finishPendingOrder = \(order\) => \{[\s\S]*?onOrderCompleted\?\.\(order\);/,
    "poll and manual check must share the completion path",
  );
});
