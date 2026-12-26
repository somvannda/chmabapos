// What to do inside each setup step, one tap at a time.
//
// Every hint names the control it points at. The coach shows the LAST hint whose
// control can be used right now, so it follows the merchant without tracking
// clicks: Charge only becomes usable once the cart has an item, and "Complete
// sale" only exists once the payment window is open. A hint with `whileEmpty`
// steps aside as soon as its field has a value, or when `unless` is on the page.
//
// Pure data and logic: no React, so it runs under node:test.

export const SETUP_TOUR = {
  "first-sale": {
    minutes: 1,
    hints: [
      { key: "tour.first-sale.1", selector: '[data-coach="pos-product"]:not(:disabled)' },
      { key: "tour.first-sale.1b", selector: '[data-coach="pos-add-item"]', optional: true },
      { key: "tour.first-sale.2", selector: '[data-coach="pos-charge"]' },
      { key: "tour.first-sale.3", selector: '[data-coach="pos-new-sale"]' },
    ],
  },
  "add-product": {
    minutes: 2,
    hints: [
      { key: "tour.add-product.1", selector: '[data-coach="catalog-add-product"]' },
      { key: "tour.add-product.2", selector: '[data-coach="product-form"] input[name="name"]', whileEmpty: true },
      { key: "tour.add-product.3", selector: '[data-coach="product-form"] input[name="price"]', whileEmpty: true },
      { key: "tour.add-product.5", selector: '[data-coach="product-form"] input[name="opening_stock"]', whileEmpty: true, unless: '[data-coach="product-form"] input[name="track_inventory"]:not(:checked)' },
      { key: "tour.add-product.4", selector: '[data-coach="product-save"]' },
    ],
  },
  "store-details": {
    minutes: 1,
    section: "Store settings",
    hints: [
      { key: "tour.store-details.1", selector: '[data-coach="store-address"]', whileEmpty: true },
      { key: "tour.store-details.2", selector: '[data-coach="store-save"]' },
    ],
  },
  "add-tables": {
    minutes: 2,
    section: "Tables",
    hints: [
      { key: "tour.add-tables.1", selector: '[data-coach="table-name"]', whileEmpty: true },
      { key: "tour.add-tables.2", selector: '[data-coach="settings-tables"]' },
    ],
  },
  "open-shift": {
    minutes: 1,
    hints: [
      { key: "tour.open-shift.1", selector: '[data-coach="pos-open-shift"]' },
      { key: "tour.open-shift.2", selector: '[data-coach="shift-float"]', whileEmpty: true },
      { key: "tour.open-shift.3", selector: '[data-coach="shift-confirm"]' },
    ],
  },
  payments: {
    minutes: 2,
    section: "Bank & KHQR",
    hints: [
      { key: "tour.payments.1", selector: '[data-coach="khqr-link"]', whileEmpty: true },
      { key: "tour.payments.2", selector: '[data-coach="settings-khqr"] button' },
    ],
  },
  "add-store": {
    minutes: 2,
    section: "Store settings",
    hints: [{ key: "tour.add-store.1", selector: '[data-coach="settings-add-store"]' }],
  },
  team: {
    minutes: 1,
    hints: [
      { key: "tour.team.1", selector: '[data-coach="team-invite"]' },
      { key: "tour.team.2", selector: '[data-coach="invite-email"]', whileEmpty: true },
      { key: "tour.team.3", selector: '[data-coach="invite-send"]' },
    ],
  },
};

/** The control a person could press now: enabled, on screen, and not under a window. */
export function usable(element, doc) {
  if (!element || element.disabled) return false;
  const box = element.getBoundingClientRect();
  if (box.width === 0 || box.height === 0) return false;
  const x = box.left + box.width / 2;
  const y = box.top + box.height / 2;
  const view = doc.defaultView;
  // Scrolled out of sight still counts: the coach scrolls to it.
  if (y < 0 || y > view.innerHeight || x < 0 || x > view.innerWidth) {
    return !doc.querySelector('[data-coach-window]');
  }
  const top = doc.elementFromPoint(x, y);
  return Boolean(top) && (element.contains(top) || top.contains(element) || Boolean(top.closest?.("[data-coach-overlay]")));
}

/** The hint to show, with its element; null when nothing on this screen matches. */
export function currentHint(stepId, doc, isUsable = usable) {
  const hints = SETUP_TOUR[stepId]?.hints || [];
  let fallback = null;
  // A field still waiting for a value wins over the button that needs it.
  for (const hint of hints) {
    if (!hint.whileEmpty || hint.optional || (hint.unless && doc.querySelector(hint.unless))) continue;
    const element = doc.querySelector(hint.selector);
    if (element && !String(element.value || "").trim() && isUsable(element, doc)) return { hint, element };
  }
  for (const hint of [...hints].reverse()) {
    if (hint.whileEmpty) continue;
    const element = doc.querySelector(hint.selector);
    if (element && isUsable(element, doc)) { fallback = { hint, element }; break; }
  }
  return fallback;
}

/** The hints a person reads up front; screen-dependent extras are left out. */
export function outlineFor(stepId) {
  return (SETUP_TOUR[stepId]?.hints || []).filter((hint) => !hint.optional);
}
