function isTemplateMap(value) {
  return Boolean(value && typeof value === "object" && !Array.isArray(value) && Object.keys(value).length);
}

// Named receipt templates and the active/default template choice are shared
// by the whole workspace on `company`, while each store keeps its own receipt
// fields (prefix, logo, note, paper size, etc.). Older stores may still carry
// the original per-store templates or selection; use them only until the
// company has shared ones.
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
    ...sharedSelection,
    receipt_templates: {
      ...sharedSales,
      ...(Array.isArray(legacySales.buyback) ? { buyback: legacySales.buyback } : {}),
    },
    buyback_receipt_templates: { ...sharedBuyback },
  };
}
