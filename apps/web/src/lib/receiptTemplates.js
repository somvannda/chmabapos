function isTemplateMap(value) {
  return Boolean(value && typeof value === "object" && !Array.isArray(value) && Object.keys(value).length);
}

// Receipt configuration fields that belong to the workspace rather than a single
// store. Order prefixes are included so every branch prints the same numbering
// style; only store identity (name, address, phone, email) comes from the store.
export const SHARED_RECEIPT_PREFERENCE_KEYS = [
  "receipt_prefix",
  "tax_label",
  "tax_inclusive",
  "charge_tax",
  "receipt_note",
  "receipt_size",
  "receipt_template",
  "receipt_logo",
  "receipt_language",
  "receipt_labels",
  "receipt_show_name",
  "receipt_show_sku",
  "receipt_show_variant",
  "receipt_show_attributes",
  "receipt_show_serial",
  "buyback_receipt_prefix",
  "buyback_receipt_size",
  "buyback_receipt_template",
  "buyback_receipt_logo",
  "buyback_receipt_declaration",
  "buyback_receipt_note",
  "receipt_templates",
  "buyback_receipt_templates",
  "receipt_active_template",
  "receipt_default_template",
  "buyback_receipt_active_template",
  "buyback_receipt_default_template",
  "receipt_layout",
];

// Receipt design fields and template choices are shared by the whole workspace
// on `company`; stores keep only unrelated preferences and the printed store
// contact details. Older stores may still carry the original per-store receipt
// values; use them only until the company has shared ones.
export function receiptPreferences(workspace) {
  const storePrefs = workspace?.store?.preferences || {};
  const company = workspace?.company || {};
  const legacySales = storePrefs.receipt_templates && typeof storePrefs.receipt_templates === "object" && !Array.isArray(storePrefs.receipt_templates)
    ? storePrefs.receipt_templates
    : {};
  const legacyBuyback = storePrefs.buyback_receipt_templates && typeof storePrefs.buyback_receipt_templates === "object" && !Array.isArray(storePrefs.buyback_receipt_templates)
    ? storePrefs.buyback_receipt_templates
    : {};
  const hasSharedSales = isTemplateMap(company.receipt_templates);
  const hasSharedBuyback = isTemplateMap(company.buyback_receipt_templates);
  const sharedSales = hasSharedSales
    ? company.receipt_templates
    : Object.fromEntries(Object.entries(legacySales).filter(([name]) => name !== "buyback"));
  const sharedBuyback = hasSharedBuyback ? company.buyback_receipt_templates : legacyBuyback;
  const sharedDesign = {};
  for (const key of ["receipt_preferences", "buyback_receipt_preferences"]) {
    const value = company[key];
    if (value && typeof value === "object" && !Array.isArray(value)) Object.assign(sharedDesign, value);
  }
  const sharedSelection = {};
  if (hasSharedSales) {
    for (const key of ["receipt_active_template", "receipt_default_template"]) {
      if (typeof company[key] === "string" && company[key]) sharedSelection[key] = company[key];
    }
  }
  if (hasSharedBuyback) {
    for (const key of ["buyback_receipt_active_template", "buyback_receipt_default_template"]) {
      if (typeof company[key] === "string" && company[key]) sharedSelection[key] = company[key];
    }
  }
  return {
    ...storePrefs,
    ...sharedDesign,
    ...sharedSelection,
    receipt_templates: {
      ...sharedSales,
      ...(Array.isArray(legacySales.buyback) ? { buyback: legacySales.buyback } : {}),
    },
    buyback_receipt_templates: { ...sharedBuyback },
  };
}
