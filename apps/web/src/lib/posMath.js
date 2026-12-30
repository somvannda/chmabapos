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

/**
 * The price a serial unit sells for: its own override when set, otherwise the
 * catalog price for its product/variant. Search hits carry the already-computed
 * price on `price`; serial rows carry the override on `selling_price`.
 */
export function effectiveSerialPrice(serial, catalogPrice) {
  for (const candidate of [serial?.selling_price, serial?.price]) {
    if (candidate !== null && candidate !== undefined && candidate !== "") return Number(candidate) || 0;
  }
  return Number(catalogPrice) || 0;
}

/**
 * Split one cart line into priced lines after specific serial units are picked.
 * Units at the same price stay together; different override prices become
 * separate lines so the displayed total matches what the API will charge.
 */
export function splitCartLineForSerials(entry, chosenSerials, candidates) {
  const chosen = Array.isArray(chosenSerials) ? chosenSerials : [];
  if (chosen.length === 0) return [{ ...entry, serials: [], quantity: entry.quantity }];
  const fallback = Number(entry.catalog_price ?? entry.price);
  const groups = new Map();
  for (const serialNumber of chosen) {
    const candidate = (Array.isArray(candidates) ? candidates : []).find((row) => row.serial_number === serialNumber);
    const price = effectiveSerialPrice(candidate, fallback);
    groups.set(price, [...(groups.get(price) || []), serialNumber]);
  }
  const baseKey = String(entry.lineKey || entry.id).split("@")[0];
  return [...groups.entries()].map(([price, serials]) => ({
    ...entry,
    price,
    catalog_price: fallback,
    lineKey: `${baseKey}@${price.toFixed(2)}`,
    serials,
    quantity: serials.length,
  }));
}

/** Reprice every pending serial line in the cart at once. */
export function applySerialSelectionsToCart(cart, lines, serialsByKey) {
  const pendingByKey = new Map((Array.isArray(lines) ? lines : []).map((line) => [line.lineKey, line]));
  return (Array.isArray(cart) ? cart : []).flatMap((entry) => {
    const key = entry.lineKey || entry.id;
    const line = pendingByKey.get(key);
    if (!line) return [entry];
    return splitCartLineForSerials(entry, serialsByKey?.[key], line.candidates || []);
  });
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
