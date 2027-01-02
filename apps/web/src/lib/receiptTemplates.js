function isTemplateMap(value) {
  return Boolean(value && typeof value === "object" && !Array.isArray(value) && Object.keys(value).length);
}

// Named receipt templates are shared by the whole workspace on `company`,
// while each store keeps its own active/default choice and receipt fields.
// Older stores may still carry the original per-store templates; use them only
// until the company has shared ones.
export function receiptPreferences(workspace) {
  const storePrefs = workspace?.store?.preferences || {};
  const company = workspace?.company || {};
  const legacySales = storePrefs.receipt_templates && typeof storePrefs.receipt_templates === "object" && !Array.isArray(storePrefs.receipt_templates)
    ? storePrefs.receipt_templates
    : {};
  const legacyBuyback = storePrefs.buyback_receipt_templates && typeof storePrefs.buyback_receipt_templates === "object" && !Array.isArray(storePrefs.buyback_receipt_templates)
    ? storePrefs.buyback_receipt_templates
    : {};
  const sharedSales = isTemplateMap(company.receipt_templates)
    ? company.receipt_templates
    : Object.fromEntries(Object.entries(legacySales).filter(([name]) => name !== "buyback"));
  const sharedBuyback = isTemplateMap(company.buyback_receipt_templates) ? company.buyback_receipt_templates : legacyBuyback;
  return {
    ...storePrefs,
    receipt_templates: {
      ...sharedSales,
      ...(Array.isArray(legacySales.buyback) ? { buyback: legacySales.buyback } : {}),
    },
    buyback_receipt_templates: { ...sharedBuyback },
  };
}
