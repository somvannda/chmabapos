// Purchase-order detail maths.
//
// A line's unit cost is what the store paid per unit when the stock was
// received, and it is the cost basis the margin report freezes onto a sale.
// Keeping the arithmetic out of the modal lets the "not recorded" case be
// tested instead of only being seen when a real order opens.

/** Whether a purchase-order line recorded the cost it was bought at. */
export function hasLineCost(item) {
  return item?.unit_cost !== null && item?.unit_cost !== undefined && item?.unit_cost !== "";
}

/** What one received line actually cost, or null when no cost was recorded. */
export function receivedLineCost(item) {
  if (!hasLineCost(item)) return null;
  return (Number(item.received_quantity) || 0) * (Number(item.unit_cost) || 0);
}

/**
 * Ordered and received totals for one order.
 *
 * `anyCost` is false when no line recorded a cost, so the UI can show a dash
 * rather than a misleading $0.00. `missingCost` is true when at least one line
 * did not record one, because that is what leaves a sale to fall back to the
 * product or variant cost.
 */
export function purchaseOrderTotals(items = []) {
  const rows = items || [];
  const totals = rows.reduce((acc, item) => {
    const quantity = Number(item.quantity) || 0;
    const received = Number(item.received_quantity) || 0;
    const cost = Number(item.unit_cost) || 0;
    acc.orderedUnits += quantity;
    acc.receivedUnits += received;
    acc.orderValue += quantity * cost;
    acc.receivedValue += received * cost;
    return acc;
  }, { orderedUnits: 0, receivedUnits: 0, orderValue: 0, receivedValue: 0 });
  return {
    ...totals,
    anyCost: rows.some(hasLineCost),
    missingCost: rows.some((item) => !hasLineCost(item)),
  };
}
