// Pure POS helpers, kept free of React/JSX so they can be unit-tested with node:test.

/**
 * Round to cents the way the API does (half up). `toFixed` rounds the binary value,
 * so 0.425 became 0.42 while the API charged 0.43, and an exact cash payment was
 * refused as one cent short.
 */
export function roundMoney(value) {
  return Math.round(Number(((Number(value) || 0) * 100).toPrecision(12))) / 100;
}

/** The store's tax rate. 0 is a real rate; only a missing one falls back to 10. */
export function storeTaxPercent(rate) {
  const value = rate === null || rate === undefined || rate === "" ? NaN : Number(rate);
  return Number.isFinite(value) ? value : 10;
}

/** Cart discount: `amount` mode is a flat value clamped to the subtotal, otherwise a percentage (max 100). */
export function computeDiscount(subtotal, mode, input) {
  const value = Math.max(0, Number(input) || 0);
  if (mode === "amount") return roundMoney(Math.min(value, subtotal));
  return roundMoney(subtotal * Math.min(100, value) / 100);
}

/** Keep serials that are sellable for this store/variant: unattributed (null store/variant) units are allowed. */
export function serialCandidatesFor(candidates, { storeId, variantId } = {}) {
  const list = Array.isArray(candidates) ? candidates : [];
  return list.filter((serial) => (!serial.store_id || serial.store_id === storeId) && (!serial.variant_id || (variantId && serial.variant_id === variantId)));
}

/** Currency objects the store has enabled, for the payment modal. */
export function enabledCompanyCurrencies(companyCurrencies) {
  return (Array.isArray(companyCurrencies) ? companyCurrencies : []).filter((row) => row && row.is_enabled && row.currency).map((row) => row.currency);
}

/** Normalize a typed or scanned term so serial, SKU, barcode and IMEI compare consistently. */
export function normalizeScanTerm(value) {
  return String(value ?? "").trim().toLowerCase();
}

/**
 * Resolve an exact scan/type into the unit or product line it identifies.
 * Serials win over products because a serial names one physical unit, so a
 * scan of a tracked device must add that device rather than a plain line.
 * Returns `{ kind: "serial", serial }`, `{ kind: "product", product }` or null.
 */
export function matchScan(term, { products = [], serials = [] } = {}) {
  const value = normalizeScanTerm(term);
  if (!value) return null;
  const serial = serials.find((row) => normalizeScanTerm(row.serial_number) === value || normalizeScanTerm(row.imei) === value);
  if (serial) return { kind: "serial", serial };
  const product = products.find((row) => normalizeScanTerm(row.sku) === value || normalizeScanTerm(row.barcode) === value);
  if (product) return { kind: "product", product };
  return null;
}

/**
 * Tap an option in a modifier group, within the group's limit. A choose-one group
 * swaps: picking oat milk replaces whole milk instead of charging for both.
 */
export function toggleOption(selected, name, group) {
  const limit = Number(group?.max_select) || Infinity;
  if (limit === 1) return selected.includes(name) && !group?.is_required ? [] : [name];
  if (selected.includes(name)) return selected.filter((value) => value !== name);
  return selected.length >= limit ? selected : [...selected, name];
}

/**
 * How many the register may sell. An item that is not stock-tracked (a made-to-order
 * drink, a service) has no limit, so it is undefined rather than its unused count:
 * a latte showed "0 left" and could not be sold.
 */
export function sellableStock(product, onHand) {
  return product?.track_inventory === false && !product?.track_serials ? undefined : onHand;
}
