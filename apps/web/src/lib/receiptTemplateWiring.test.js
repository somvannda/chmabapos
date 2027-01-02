import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

// Guards the split between shared receipt layout templates and per-store
// receipt settings. Layout templates live on the workspace company so every
// store can reuse them; paper size, logo, note and active/default selection
// stay on the store. Rendering is not available in this suite, so these static
// checks pin the wiring down.
const read = (relative) =>
  readFileSync(new URL(relative, import.meta.url), "utf8").replace(/\r\n/g, "\n");
const receipts = read("../features/receipts.jsx");
const settings = read("../features/settings.jsx");

test("shared receipt templates: the editor receives the company updater", () => {
  assert.match(
    settings,
    /<ReceiptsPane[^>]*onUpdateCompany=\{onUpdateCompany\}/,
    "Settings must let ReceiptsPane save shared templates on the company",
  );
});

test("shared receipt templates: saving a layout writes templates to the company and fields to the store", () => {
  const persist = receipts.match(/const persist = async[\s\S]*?const save = /);
  assert.ok(persist, "ReceiptsPane must keep a persist helper");
  assert.match(
    persist[0],
    /onUpdateCompany\(companyPatch, \{ silent: true, refresh: false \}\)/,
    "layouts should save to the company without a duplicate toast or refresh",
  );
  assert.match(
    persist[0],
    /buyback_receipt_templates: nextTemplates[\s\S]*buyback_receipt_active_template: active[\s\S]*buyback_receipt_default_template: def[\s\S]*buyback_receipt_preferences: buybackForm[\s\S]*receipt_templates: nextTemplates[\s\S]*receipt_active_template: active[\s\S]*receipt_default_template: def[\s\S]*receipt_preferences: form/,
    "sales and buyback layouts, design fields and active/default choices must be sent as shared company values",
  );
  assert.match(
    persist[0],
    /SHARED_RECEIPT_PREFERENCE_KEYS/,
    "saving must strip shared receipt fields from the store preferences update",
  );
  assert.doesNotMatch(
    persist[0],
    /\.\.\.prefs,/,
    "saving must not copy shared company templates back into the store preferences",
  );
});

test("shared receipt templates: live preview drafts override shared company design", () => {
  assert.match(
    receipts,
    /const pw = \{[\s\S]*?receipt_preferences: \{\}[\s\S]*?buyback_receipt_preferences: \{\}/,
    "sales live preview must clear shared design so the draft wins",
  );
  assert.match(
    receipts,
    /const previewWorkspace = \{[\s\S]*?receipt_preferences: \{\}[\s\S]*?buyback_receipt_preferences: \{\}/,
    "buyback live preview must clear shared design so the draft wins",
  );
});

test("shared receipt templates: receipt bodies read effective shared templates", () => {
  for (const name of ["ReceiptProfessionalBody", "ReceiptClassicBody", "BuybackReceiptBody"]) {
    const body = receipts.slice(receipts.indexOf(`function ${name}(`));
    assert.match(
      body.slice(0, 600),
      /const prefs = receiptPreferences\(workspace\)/,
      `${name} must resolve layouts through the shared-template helper`,
    );
  }
});
