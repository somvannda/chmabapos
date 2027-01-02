import test from "node:test";
import assert from "node:assert/strict";
import { receiptPreferences } from "./receiptTemplates.js";

const salesLayout = [{ id: "logo", type: "logo", enabled: true }];
const buybackLayout = [{ id: "device", type: "device", enabled: true }];

test("shared receipt templates: company templates apply to every store", () => {
  const workspace = {
    company: {
      receipt_templates: { Compact: salesLayout },
      buyback_receipt_templates: { TradeIn: buybackLayout },
    },
    store: {
      preferences: {
        receipt_active_template: "Compact",
        receipt_default_template: "Compact",
        buyback_receipt_active_template: "TradeIn",
      },
    },
  };
  const prefs = receiptPreferences(workspace);
  assert.deepEqual(prefs.receipt_templates, { Compact: salesLayout });
  assert.deepEqual(prefs.buyback_receipt_templates, { TradeIn: buybackLayout });
  assert.equal(prefs.receipt_active_template, "Compact");
  assert.equal(prefs.buyback_receipt_active_template, "TradeIn");
});

test("shared receipt templates: the company's active/default choice overrides another store's old selection", () => {
  const compactLayout = [{ id: "logo", type: "logo", enabled: true }];
  const modernLayout = [{ id: "items", type: "items", enabled: true }];
  const workspace = {
    company: {
      receipt_templates: { Compact: compactLayout, Modern: modernLayout },
      receipt_active_template: "Modern",
      receipt_default_template: "Modern",
      buyback_receipt_templates: { TradeIn: buybackLayout },
      buyback_receipt_active_template: "TradeIn",
      buyback_receipt_default_template: "TradeIn",
    },
    store: {
      preferences: {
        receipt_active_template: "Compact",
        receipt_default_template: "Compact",
        buyback_receipt_active_template: "Old",
        buyback_receipt_default_template: "Old",
      },
    },
  };
  const prefs = receiptPreferences(workspace);
  assert.equal(prefs.receipt_active_template, "Modern");
  assert.equal(prefs.receipt_default_template, "Modern");
  assert.equal(prefs.buyback_receipt_active_template, "TradeIn");
  assert.equal(prefs.buyback_receipt_default_template, "TradeIn");
});

test("shared receipt templates: company receipt design fields override another store's old look", () => {
  const workspace = {
    company: {
      receipt_templates: { Modern: [{ id: "items", type: "items", enabled: true }] },
      receipt_active_template: "Modern",
      receipt_default_template: "Modern",
      receipt_preferences: {
        receipt_prefix: "AIS",
        receipt_size: "a5",
        receipt_template: "professional",
        receipt_logo: "data:image/png;base64,abc",
        receipt_language: "both",
        receipt_labels: { en: { receipt_heading: "INVOICE" }, km: {} },
        receipt_note: "Shared note",
        receipt_show_sku: false,
        tax_label: "VAT",
        tax_inclusive: false,
        charge_tax: true,
      },
      buyback_receipt_templates: { TradeIn: buybackLayout },
      buyback_receipt_active_template: "TradeIn",
      buyback_receipt_default_template: "TradeIn",
      buyback_receipt_preferences: {
        buyback_receipt_prefix: "BB",
        buyback_receipt_size: "a5",
        buyback_receipt_template: "professional",
        buyback_receipt_logo: "data:image/png;base64,abc",
        buyback_receipt_declaration: "Shared declaration",
        buyback_receipt_note: "Shared buyback note",
      },
    },
    store: {
      preferences: {
        receipt_prefix: "CHM",
        receipt_size: "thermal",
        receipt_template: "classic",
        receipt_logo: "",
        receipt_language: "en",
        receipt_note: "Old note",
        receipt_show_sku: true,
        buyback_receipt_size: "thermal",
        loyalty_enabled: true,
      },
    },
  };
  const prefs = receiptPreferences(workspace);
  assert.equal(prefs.receipt_prefix, "AIS");
  assert.equal(prefs.receipt_size, "a5");
  assert.equal(prefs.receipt_template, "professional");
  assert.equal(prefs.receipt_logo, "data:image/png;base64,abc");
  assert.equal(prefs.receipt_language, "both");
  assert.equal(prefs.receipt_note, "Shared note");
  assert.equal(prefs.receipt_show_sku, false);
  assert.equal(prefs.tax_label, "VAT");
  assert.equal(prefs.buyback_receipt_size, "a5");
  assert.equal(prefs.buyback_receipt_template, "professional");
  assert.equal(prefs.buyback_receipt_declaration, "Shared declaration");
  assert.equal(prefs.loyalty_enabled, true);
});

test("shared receipt templates: a store's legacy templates are used until the company has shared ones", () => {
  const legacyBuyback = [{ id: "payout", type: "payout", enabled: true }];
  const workspace = {
    company: { receipt_templates: {}, buyback_receipt_templates: {} },
    store: {
      preferences: {
        receipt_templates: { Legacy: salesLayout, buyback: legacyBuyback },
        buyback_receipt_templates: { LegacyBuyback: buybackLayout },
      },
    },
  };
  const prefs = receiptPreferences(workspace);
  assert.deepEqual(prefs.receipt_templates, { Legacy: salesLayout, buyback: legacyBuyback });
  assert.deepEqual(prefs.buyback_receipt_templates, { LegacyBuyback: buybackLayout });
});

test("shared receipt templates: company templates do not mutate or copy store preferences", () => {
  const companyTemplates = { Shared: salesLayout };
  const workspace = {
    company: { receipt_templates: companyTemplates, buyback_receipt_templates: {} },
    store: { preferences: { receipt_templates: { Old: [] }, receipt_prefix: "CHM" } },
  };
  const prefs = receiptPreferences(workspace);
  assert.deepEqual(prefs.receipt_templates, { Shared: salesLayout });
  assert.equal(prefs.receipt_prefix, "CHM");
  assert.deepEqual(workspace.store.preferences.receipt_templates, { Old: [] });
  assert.notEqual(prefs.buyback_receipt_templates, workspace.company.buyback_receipt_templates);
});

test("shared receipt templates: legacy single buyback layout stays available when no named map exists", () => {
  const workspace = {
    company: {},
    store: {
      preferences: {
        receipt_templates: { buyback: buybackLayout },
      },
    },
  };
  const prefs = receiptPreferences(workspace);
  assert.deepEqual(prefs.receipt_templates, { buyback: buybackLayout });
  assert.deepEqual(prefs.buyback_receipt_templates, {});
});
