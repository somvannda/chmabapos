"""Route -> permission matrix.

The QA audit found role guards added endpoint by endpoint, which makes it easy
for a new endpoint to ship without one. This test pins the guard for every route
under a business prefix so that a new route fails CI until someone decides who
may call it.

``EXPECTED`` is that decision: ``(method, path) -> guard signature(s)``.
An empty tuple means "any authenticated member", which is deliberate for reads
the cashier dashboard needs (for example ``GET /reports/summary``).

Guard signatures come from the closures in ``app.deps``:

* ``roles:a,b``                 - ``require_roles``
* ``perm:x``                    - ``require_permission``
* ``roles:a,b+perm:x``          - ``require_roles_or_permission``
"""
from __future__ import annotations

import inspect

import pytest
from fastapi.routing import APIRoute

from app.deps import (
    get_current_membership,
    get_current_user,
    get_platform_admin,
    get_store_context,
    get_store_context_read,
    require_permission,
    require_roles,
    require_roles_or_permission,
)
from app.main import app

# First path segment under /api/v1 that carries store/company business data.
BUSINESS_PREFIXES = {
    "approval-policy", "approvals", "billing", "categories", "combos", "company",
    "customers", "dining", "exchange-rates", "expense-budgets", "expense-categories", "expenses", "held-orders", "inventory", "media",
    "modifier-groups", "orders", "products", "purchases", "repair-orders", "reports", "roles",
    "serial-photos", "serials", "settings", "shifts", "stores", "supplier-bills", "suppliers",
    "team", "tickets", "trade-ins", "warranty-claims", "workspace",
}

# Public by design: the credential is the request (login, webhook signature,
# signed unsubscribe link, anonymous telemetry), not a session.
PUBLIC_PREFIXES = {
    "/api/v1/auth/": "login, registration and password reset",
    "/api/v1/public/": "storefront and shopper auth",
    "/api/v1/webhooks/": "signed provider webhooks",
    "/api/v1/mock/": "local mock payment provider",
    "/api/v1/telemetry/": "anonymous telemetry ingestion",
    "/api/v1/email/": "signed unsubscribe links",
}

# Authenticated members only, no role split by design.
MEMBER_PREFIXES = {
    "/api/v1/support/": "support inbox for every member",
    "/api/v1/store-chat/": "store chat for every member",
    "/api/v1/notifications/": "a member's own notifications",
    "/api/v1/printing/": "QZ signing for the member's own register",
    "/api/v1/workspaces/": "a member's own workspaces",
    "/api/v1/workspace/": "a member's own workspace actions",
}

# The invitee is not a member yet, so the invitation token is the credential.
UNAUTHENTICATED_BY_DESIGN = {
    ("POST", "/api/v1/team/invitations/accept"): "invitation token is the credential",
}

AUTH_SOURCES = {
    get_current_user: "user",
    get_current_membership: "membership",
    get_store_context: "store",
    get_store_context_read: "store_read",
    get_platform_admin: "platform",
}

def _inner(factory):
    """The ``dependency`` closure a guard factory creates."""
    return [value for value in factory.__code__.co_consts if inspect.iscode(value)][0]


_GUARD_KINDS = {
    _inner(require_roles): "roles",
    _inner(require_permission): "perm",
    _inner(require_roles_or_permission): "roles_or_perm",
}


def _guard_signature(callable_):
    code = getattr(callable_, "__code__", None)
    kind = _GUARD_KINDS.get(code) if code else None
    if kind is None:
        return None
    cells = [cell.cell_contents for cell in (callable_.__closure__ or ())]
    if kind == "perm":
        return "perm:" + ",".join(sorted(cells[0]))
    roles = [cell for cell in cells if isinstance(cell, tuple) and all(isinstance(v, str) for v in cell)][0]
    if kind == "roles":
        return "roles:" + ",".join(sorted(roles))
    permissions = [cell for cell in cells if isinstance(cell, tuple) and cell is not roles][0]
    return "roles:" + ",".join(sorted(roles)) + "+perm:" + ",".join(sorted(permissions))


def _inspect(dependant, depth=0):
    guards: list[str] = []
    auth: set[str] = set()
    for sub in dependant.dependencies:
        signature = _guard_signature(sub.call)
        if signature:
            guards.append(signature)
        source = AUTH_SOURCES.get(sub.call)
        if source:
            auth.add(source)
        if depth < 3:
            nested_guards, nested_auth = _inspect(sub, depth + 1)
            guards.extend(nested_guards)
            auth |= nested_auth
    return sorted(set(guards)), auth


def _routes():
    for route in app.routes:
        if not isinstance(route, APIRoute) or not route.path.startswith("/api/v1"):
            continue
        guards, auth = _inspect(route.dependant)
        for method in sorted(m for m in route.methods if m in {"GET", "POST", "PUT", "PATCH", "DELETE"}):
            yield method, route.path, guards, auth


def _first_segment(path: str) -> str:
    parts = path.split("/")
    return parts[3] if len(parts) > 3 else ""


def _business_routes():
    return {
        (method, path): guards
        for method, path, guards, _auth in _routes()
        if _first_segment(path) in BUSINESS_PREFIXES
    }


EXPECTED: dict[tuple[str, str], tuple[str, ...]] = {
    ("GET", "/api/v1/approval-policy"): ('roles:inventory_manager,manager,owner+perm:approvals.decide',),
    ("PUT", "/api/v1/approval-policy"): ('roles:owner+perm:approvals.policy_manage',),
    ("GET", "/api/v1/approvals"): ('roles:inventory_manager,manager,owner+perm:approvals.decide',),
    ("POST", "/api/v1/approvals/{request_id}/approve"): ('roles:inventory_manager,manager,owner+perm:approvals.decide',),
    ("POST", "/api/v1/approvals/{request_id}/reject"): ('roles:inventory_manager,manager,owner+perm:approvals.decide',),
    ("DELETE", "/api/v1/billing/checkout"): ('roles:owner+perm:billing.manage',),
    ("POST", "/api/v1/billing/checkout"): ('roles:owner+perm:billing.manage',),
    ("GET", "/api/v1/billing/payments"): ('roles:owner+perm:billing.manage',),
    ("GET", "/api/v1/billing/receipts"): ('roles:owner+perm:billing.manage',),
    ("DELETE", "/api/v1/billing/schedule"): ('roles:owner+perm:billing.manage',),
    ("PUT", "/api/v1/billing/schedule"): ('roles:owner+perm:billing.manage',),
    ("GET", "/api/v1/billing/subscription"): ('roles:owner+perm:billing.manage',),
    ("GET", "/api/v1/billing/usage"): ('roles:owner+perm:billing.manage',),
    ("GET", "/api/v1/categories"): (),
    ("POST", "/api/v1/categories"): ('roles:inventory_manager,manager,owner+perm:catalog.manage',),
    ("DELETE", "/api/v1/categories/{category_id}"): ('roles:inventory_manager,manager,owner+perm:catalog.manage',),
    ("PATCH", "/api/v1/categories/{category_id}"): ('roles:inventory_manager,manager,owner+perm:catalog.manage',),
    ("GET", "/api/v1/combos"): (),
    ("POST", "/api/v1/combos"): ('roles:inventory_manager,manager,owner+perm:catalog.manage',),
    ("DELETE", "/api/v1/combos/{combo_id}"): ('roles:inventory_manager,manager,owner+perm:catalog.manage',),
    ("PATCH", "/api/v1/combos/{combo_id}"): ('roles:inventory_manager,manager,owner+perm:catalog.manage',),
    ("PATCH", "/api/v1/company"): ('roles:owner+perm:settings.manage',),
    ("POST", "/api/v1/company/payment-link/test-scan"): ('roles:owner+perm:settings.manage',),
    ("POST", "/api/v1/company/payment-link/test-scan/status"): ('roles:owner+perm:settings.manage',),
    ("POST", "/api/v1/company/payment-link/verify"): ('roles:owner+perm:settings.manage',),
    ("GET", "/api/v1/customers"): ('roles:cashier,manager,owner+perm:customers.manage',),
    ("POST", "/api/v1/customers"): ('roles:cashier,manager,owner+perm:customers.manage',),
    ("DELETE", "/api/v1/customers/{customer_id}"): ('roles:cashier,manager,owner+perm:customers.manage',),
    ("GET", "/api/v1/customers/{customer_id}"): (),
    ("PATCH", "/api/v1/customers/{customer_id}"): ('roles:cashier,manager,owner+perm:customers.manage',),
    ("PATCH", "/api/v1/customers/{customer_id}/points"): ('roles:manager,owner+perm:loyalty.adjust',),
    ("POST", "/api/v1/customers/{customer_id}/redeem"): ('roles:cashier,manager,owner+perm:loyalty.redeem',),
    ("GET", "/api/v1/dining/areas"): (),
    ("POST", "/api/v1/dining/areas"): ('roles:manager,owner+perm:dining.config',),
    ("DELETE", "/api/v1/dining/areas/{area_id}"): ('roles:manager,owner+perm:dining.config',),
    ("PATCH", "/api/v1/dining/areas/{area_id}"): ('roles:manager,owner+perm:dining.config',),
    ("GET", "/api/v1/dining/reservations"): (),
    ("POST", "/api/v1/dining/reservations"): ('roles:cashier,manager,owner+perm:dining.operate',),
    ("DELETE", "/api/v1/dining/reservations/{reservation_id}"): ('roles:cashier,manager,owner+perm:dining.operate',),
    ("PATCH", "/api/v1/dining/reservations/{reservation_id}"): ('roles:cashier,manager,owner+perm:dining.operate',),
    ("GET", "/api/v1/dining/tables"): (),
    ("POST", "/api/v1/dining/tables"): ('roles:manager,owner+perm:dining.config',),
    ("DELETE", "/api/v1/dining/tables/{table_id}"): ('roles:manager,owner+perm:dining.config',),
    ("PATCH", "/api/v1/dining/tables/{table_id}"): ('roles:manager,owner+perm:dining.config',),
    ("POST", "/api/v1/dining/tables/{table_id}/rotate-qr"): ('roles:manager,owner+perm:dining.config',),
    ("GET", "/api/v1/exchange-rates"): (),
    ("POST", "/api/v1/exchange-rates"): ('roles:owner+perm:settings.manage',),
    ("GET", "/api/v1/exchange-rates/quote"): (),
    ("PATCH", "/api/v1/exchange-rates/{exchange_rate_id}"): ('roles:owner+perm:settings.manage',),
    ("GET", "/api/v1/expense-categories"): ('roles:manager,owner+perm:expenses.view',),
    ("GET", "/api/v1/expense-budgets"): ('roles:manager,owner+perm:expenses.view',),
    ("PUT", "/api/v1/expense-budgets"): ('roles:manager,owner+perm:expenses.manage',),
    ("POST", "/api/v1/expense-categories"): ('roles:manager,owner+perm:expenses.manage',),
    ("DELETE", "/api/v1/expense-categories/{category_id}"): ('roles:manager,owner+perm:expenses.manage',),
    ("PATCH", "/api/v1/expense-categories/{category_id}"): ('roles:manager,owner+perm:expenses.manage',),
    ("GET", "/api/v1/expenses"): ('roles:manager,owner+perm:expenses.view',),
    ("POST", "/api/v1/expenses"): ('roles:manager,owner+perm:expenses.manage',),
    ("GET", "/api/v1/expenses/{expense_id}"): ('roles:manager,owner+perm:expenses.view',),
    ("DELETE", "/api/v1/expenses/{expense_id}"): ('roles:manager,owner+perm:expenses.manage',),
    ("PATCH", "/api/v1/expenses/{expense_id}"): ('roles:manager,owner+perm:expenses.manage',),
    ("POST", "/api/v1/expenses/{expense_id}/submit"): ('roles:manager,owner+perm:expenses.manage',),
    ("POST", "/api/v1/expenses/{expense_id}/void"): ('roles:manager,owner+perm:expenses.manage',),
    ("GET", "/api/v1/held-orders"): ('roles:cashier,manager,owner+perm:held_orders.use',),
    ("POST", "/api/v1/held-orders"): ('roles:cashier,manager,owner+perm:held_orders.use',),
    ("DELETE", "/api/v1/held-orders/{held_id}"): ('roles:cashier,manager,owner+perm:held_orders.use',),
    ("PATCH", "/api/v1/held-orders/{held_id}"): ('roles:cashier,manager,owner+perm:held_orders.use',),
    ("POST", "/api/v1/held-orders/{held_id}/fire"): ('roles:cashier,manager,owner+perm:held_orders.use',),
    ("PATCH", "/api/v1/held-orders/{held_id}/items"): ('roles:cashier,manager,owner+perm:held_orders.use',),
    ("POST", "/api/v1/held-orders/{held_id}/merge"): ('roles:cashier,manager,owner+perm:held_orders.use',),
    ("POST", "/api/v1/held-orders/{held_id}/split"): ('roles:cashier,manager,owner+perm:held_orders.use',),
    ("POST", "/api/v1/held-orders/{held_id}/transfer"): ('roles:cashier,manager,owner+perm:held_orders.use',),
    ("GET", "/api/v1/inventory"): ('roles:cashier,inventory_manager,manager,owner+perm:inventory.view',),
    ("GET", "/api/v1/inventory/expiring-batches"): (),
    ("GET", "/api/v1/inventory/movements"): ('roles:cashier,inventory_manager,manager,owner+perm:inventory.view',),
    ("POST", "/api/v1/inventory/transfers"): ('roles:inventory_manager,manager,owner+perm:inventory.manage',),
    ("PATCH", "/api/v1/inventory/{product_id}"): ('roles:inventory_manager,manager,owner+perm:inventory.manage',),
    ("POST", "/api/v1/inventory/{product_id}/restock"): ('roles:inventory_manager,manager,owner+perm:inventory.manage',),
    ("POST", "/api/v1/inventory/{product_id}/variant-transfer"): ('roles:inventory_manager,manager,owner+perm:inventory.manage',),
    ("GET", "/api/v1/media/assets"): ('roles:inventory_manager,manager,owner+perm:catalog.manage',),
    ("POST", "/api/v1/media/assets"): ('roles:inventory_manager,manager,owner+perm:catalog.manage',),
    ("DELETE", "/api/v1/media/assets/{asset_id}"): ('roles:inventory_manager,manager,owner+perm:catalog.manage',),
    ("GET", "/api/v1/modifier-groups"): (),
    ("POST", "/api/v1/modifier-groups"): ('roles:inventory_manager,manager,owner+perm:catalog.manage',),
    ("DELETE", "/api/v1/modifier-groups/{group_id}"): ('roles:inventory_manager,manager,owner+perm:catalog.manage',),
    ("PATCH", "/api/v1/modifier-groups/{group_id}"): ('roles:inventory_manager,manager,owner+perm:catalog.manage',),
    ("GET", "/api/v1/orders"): ('roles:cashier,inventory_manager,manager,owner+perm:orders.view',),
    ("POST", "/api/v1/orders"): ('roles:cashier,manager,owner+perm:sales.create',),
    ("POST", "/api/v1/orders/recheck-payments"): ('roles:inventory_manager,manager,owner+perm:orders.cancel',),
    ("GET", "/api/v1/orders/summary"): ('roles:cashier,inventory_manager,manager,owner+perm:orders.view',),
    ("GET", "/api/v1/orders/{order_id}"): (),
    ("POST", "/api/v1/orders/{order_id}/cancel"): ('roles:manager,owner+perm:orders.cancel',),
    ("POST", "/api/v1/orders/{order_id}/collect"): ('roles:cashier,manager,owner+perm:sales.collect_balance',),
    ("PATCH", "/api/v1/orders/{order_id}/delivery"): ('roles:cashier,manager,owner+perm:deliveries.manage',),
    ("POST", "/api/v1/orders/{order_id}/email-receipt"): ('roles:cashier,manager,owner+perm:sales.create',),
    ("POST", "/api/v1/orders/{order_id}/mark-paid"): ('roles:manager,owner',),
    ("PATCH", "/api/v1/orders/{order_id}/pickup"): ('roles:cashier,manager,owner+perm:sales.create',),
    ("POST", "/api/v1/orders/{order_id}/refund"): ('roles:manager,owner+perm:sales.refund',),
    ("GET", "/api/v1/orders/{order_id}/refunds"): (),
    ("GET", "/api/v1/products"): ('roles:cashier,inventory_manager,manager,owner+perm:catalog.view',),
    ("POST", "/api/v1/products"): ('roles:inventory_manager,manager,owner+perm:catalog.manage',),
    ("GET", "/api/v1/products/export.csv"): (),
    ("POST", "/api/v1/products/import"): ('roles:inventory_manager,manager,owner+perm:catalog.manage',),
    ("DELETE", "/api/v1/products/{product_id}"): ('roles:inventory_manager,manager,owner+perm:catalog.manage',),
    ("PATCH", "/api/v1/products/{product_id}"): ('roles:inventory_manager,manager,owner+perm:catalog.manage',),
    ("GET", "/api/v1/products/{product_id}/batches"): (),
    ("POST", "/api/v1/products/{product_id}/batches"): ('roles:inventory_manager,manager,owner+perm:inventory.manage',),
    ("POST", "/api/v1/products/{product_id}/image"): ('roles:inventory_manager,manager,owner+perm:catalog.manage',),
    ("GET", "/api/v1/products/{product_id}/serials"): (),
    ("POST", "/api/v1/products/{product_id}/serials"): ('roles:inventory_manager,manager,owner+perm:serials.manage',),
    ("GET", "/api/v1/products/{product_id}/supplier-prices"): ('roles:inventory_manager,manager,owner+perm:purchasing.view',),
    ("PUT", "/api/v1/products/{product_id}/supplier-prices"): ('roles:inventory_manager,manager,owner+perm:purchasing.manage',),
    ("PUT", "/api/v1/products/{product_id}/variants"): ('roles:inventory_manager,manager,owner+perm:catalog.manage',),
    ("POST", "/api/v1/products/{product_id}/variants/{variant_id}/image"): ('roles:inventory_manager,manager,owner+perm:catalog.manage',),
    ("GET", "/api/v1/purchases"): ('roles:inventory_manager,manager,owner+perm:purchasing.manage',),
    ("POST", "/api/v1/purchases"): ('roles:inventory_manager,manager,owner+perm:purchasing.manage',),
    ("DELETE", "/api/v1/purchases/{purchase_id}"): ('roles:inventory_manager,manager,owner+perm:purchasing.manage',),
    ("POST", "/api/v1/purchases/{purchase_id}/cancel"): ('roles:inventory_manager,manager,owner+perm:purchasing.manage',),
    ("PATCH", "/api/v1/purchases/{purchase_id}/lines/cost"): ('roles:inventory_manager,manager,owner+perm:purchasing.manage',),
    ("POST", "/api/v1/purchases/{purchase_id}/receive"): ('roles:inventory_manager,manager,owner+perm:purchasing.manage',),
    ("GET", "/api/v1/reports/cash-flow"): ('roles:manager,owner+perm:expenses.view',),
    ("GET", "/api/v1/reports/bills-due"): ('roles:manager,owner+perm:expenses.view',),
    ("GET", "/api/v1/reports/bills-due.csv"): ('roles:manager,owner+perm:expenses.view',),
    ("GET", "/api/v1/reports/condition"): ('roles:inventory_manager,manager,owner+perm:reports.view',),
    ("GET", "/api/v1/reports/consolidated"): ('roles:manager,owner',),
    ("GET", "/api/v1/reports/consolidated/cash-flow"): ('roles:manager,owner',),
    ("GET", "/api/v1/reports/consolidated/cash-flow.csv"): ('roles:manager,owner',),
    ("GET", "/api/v1/reports/consolidated/profit-loss"): ('roles:manager,owner',),
    ("GET", "/api/v1/reports/consolidated/profit-loss.csv"): ('roles:manager,owner',),
    ("GET", "/api/v1/reports/expense-budget.csv"): ('roles:manager,owner+perm:expenses.view',),
    ("GET", "/api/v1/reports/expenses.csv"): ('roles:manager,owner+perm:expenses.view',),
    ("GET", "/api/v1/reports/custom"): ('roles:inventory_manager,manager,owner+perm:reports.view',),
    ("POST", "/api/v1/reports/custom/ai"): ('roles:inventory_manager,manager,owner+perm:reports.view',),
    ("POST", "/api/v1/reports/custom/insights"): ('roles:inventory_manager,manager,owner+perm:reports.view',),
    ("GET", "/api/v1/reports/gdt-csv"): ('roles:inventory_manager,manager,owner+perm:reports.view',),
    ("GET", "/api/v1/reports/margin"): ('roles:inventory_manager,manager,owner+perm:reports.view',),
    ("GET", "/api/v1/reports/profit-loss"): ('roles:manager,owner+perm:expenses.view',),
    ("GET", "/api/v1/reports/profit-loss.csv"): ('roles:manager,owner+perm:expenses.view',),
    ("GET", "/api/v1/reports/reservations"): ('roles:inventory_manager,manager,owner+perm:reports.view',),
    ("GET", "/api/v1/reports/summary"): (),
    ("GET", "/api/v1/reports/transactions.csv"): (),
    ("GET", "/api/v1/roles"): (),
    ("POST", "/api/v1/roles"): ('perm:team.manage',),
    ("DELETE", "/api/v1/roles/{role_id}"): ('perm:team.manage',),
    ("PATCH", "/api/v1/roles/{role_id}"): ('perm:team.manage',),
    ("DELETE", "/api/v1/serial-photos/{photo_id}"): ('roles:inventory_manager,manager,owner+perm:serials.manage',),
    ("GET", "/api/v1/serials"): (),
    ("DELETE", "/api/v1/serials/{serial_id}"): ('roles:inventory_manager,manager,owner+perm:serials.manage',),
    ("GET", "/api/v1/serials/{serial_id}"): (),
    ("PATCH", "/api/v1/serials/{serial_id}"): ('roles:inventory_manager,manager,owner+perm:serials.manage',),
    ("GET", "/api/v1/serials/{serial_id}/conditions"): (),
    ("POST", "/api/v1/serials/{serial_id}/conditions"): ('roles:inventory_manager,manager,owner+perm:serials.manage',),
    ("GET", "/api/v1/serials/{serial_id}/photos"): (),
    ("POST", "/api/v1/serials/{serial_id}/photos"): ('roles:inventory_manager,manager,owner+perm:serials.manage',),
    ("GET", "/api/v1/serials/{serial_id}/tickets"): (),
    ("POST", "/api/v1/serials/{serial_id}/tickets"): ('roles:inventory_manager,manager,owner+perm:serials.manage',),
    ("GET", "/api/v1/settings/currencies"): (),
    ("PUT", "/api/v1/settings/currencies"): ('roles:owner+perm:settings.manage',),
    ("GET", "/api/v1/settings/session"): (),
    ("PUT", "/api/v1/settings/session"): ('roles:owner+perm:settings.manage',),
    ("GET", "/api/v1/shifts"): ('roles:cashier,manager,owner+perm:shifts.manage',),
    ("GET", "/api/v1/shifts/open"): ('roles:cashier,manager,owner+perm:shifts.manage',),
    ("POST", "/api/v1/shifts/open"): ('roles:cashier,manager,owner+perm:shifts.manage',),
    ("POST", "/api/v1/shifts/{shift_id}/close"): ('roles:cashier,manager,owner+perm:shifts.manage',),
    ("GET", "/api/v1/stores"): (),
    ("POST", "/api/v1/stores"): ('roles:owner+perm:settings.manage',),
    ("PATCH", "/api/v1/stores/{store_id}"): ('roles:owner+perm:settings.manage',),
    ("POST", "/api/v1/stores/{store_id}/payment-link/test-scan"): ('roles:owner+perm:settings.manage',),
    ("POST", "/api/v1/stores/{store_id}/payment-link/test-scan/status"): ('roles:owner+perm:settings.manage',),
    ("POST", "/api/v1/stores/{store_id}/payment-link/verify"): ('roles:owner+perm:settings.manage',),
    ("PATCH", "/api/v1/stores/{store_id}/public-order"): ('roles:owner+perm:settings.manage',),
    ("GET", "/api/v1/supplier-bills"): ('roles:manager,owner+perm:expenses.view',),
    ("POST", "/api/v1/supplier-bills"): ('roles:manager,owner+perm:expenses.manage',),
    ("PATCH", "/api/v1/supplier-bills/{bill_id}"): ('roles:manager,owner+perm:expenses.manage',),
    ("POST", "/api/v1/supplier-bills/{bill_id}/pay"): ('roles:manager,owner+perm:expenses.manage',),
    ("POST", "/api/v1/supplier-bills/{bill_id}/void"): ('roles:manager,owner+perm:expenses.manage',),
    ("GET", "/api/v1/suppliers"): ('roles:inventory_manager,manager,owner+perm:purchasing.manage',),
    ("POST", "/api/v1/suppliers"): ('roles:inventory_manager,manager,owner+perm:purchasing.manage',),
    ("DELETE", "/api/v1/suppliers/{supplier_id}"): ('roles:inventory_manager,manager,owner+perm:purchasing.manage',),
    ("PATCH", "/api/v1/suppliers/{supplier_id}"): ('roles:inventory_manager,manager,owner+perm:purchasing.manage',),
    ("GET", "/api/v1/team"): ('roles:owner+perm:team.manage',),
    ("GET", "/api/v1/team/invitations"): ('roles:owner+perm:team.manage',),
    ("POST", "/api/v1/team/invitations"): ('roles:owner+perm:team.manage',),
    ("POST", "/api/v1/team/invitations/accept"): (),
    ("DELETE", "/api/v1/team/invitations/{invitation_id}"): ('roles:owner+perm:team.manage',),
    ("POST", "/api/v1/team/invitations/{invitation_id}/accept-by-owner"): ('roles:owner+perm:team.manage',),
    ("DELETE", "/api/v1/team/{membership_id}"): ('roles:owner+perm:team.manage',),
    ("PATCH", "/api/v1/team/{membership_id}"): ('roles:owner+perm:team.manage',),
    ("PATCH", "/api/v1/tickets/{ticket_id}"): ('roles:inventory_manager,manager,owner+perm:serials.manage',),
    ("GET", "/api/v1/trade-ins"): (),
    ("POST", "/api/v1/trade-ins"): ('roles:inventory_manager,manager,owner+perm:trade_ins.manage',),
    ("GET", "/api/v1/trade-ins/{trade_in_id}"): (),
    ("POST", "/api/v1/trade-ins/{trade_in_id}/void"): ('roles:inventory_manager,manager,owner+perm:trade_ins.manage',),
    ("GET", "/api/v1/warranty-claims"): (),
    ("POST", "/api/v1/warranty-claims"): ('roles:inventory_manager,manager,owner+perm:warranty.manage',),
    ("GET", "/api/v1/warranty-claims/{claim_id}"): (),
    ("POST", "/api/v1/warranty-claims/{claim_id}/decide"): ('roles:inventory_manager,manager,owner+perm:warranty.manage',),
    ("POST", "/api/v1/warranty-claims/{claim_id}/resolve"): ('roles:inventory_manager,manager,owner+perm:warranty.manage',),
    ("POST", "/api/v1/warranty-claims/{claim_id}/supplier-credit"): ('roles:inventory_manager,manager,owner+perm:warranty.manage',),
    ("GET", "/api/v1/repair-orders"): (),
    ("POST", "/api/v1/repair-orders"): ('roles:inventory_manager,manager,owner+perm:repairs.manage',),
    ("GET", "/api/v1/repair-orders/{repair_order_id}"): (),
    ("PATCH", "/api/v1/repair-orders/{repair_order_id}"): ('roles:inventory_manager,manager,owner+perm:repairs.manage',),
    ("POST", "/api/v1/repair-orders/{repair_order_id}/lines"): ('roles:inventory_manager,manager,owner+perm:repairs.manage',),
    ("DELETE", "/api/v1/repair-orders/{repair_order_id}/lines/{line_id}"): ('roles:inventory_manager,manager,owner+perm:repairs.manage',),
    ("POST", "/api/v1/repair-orders/{repair_order_id}/quote"): ('roles:inventory_manager,manager,owner+perm:repairs.manage',),
    ("POST", "/api/v1/repair-orders/{repair_order_id}/approve"): ('roles:manager,owner+perm:repairs.collect',),
    ("POST", "/api/v1/repair-orders/{repair_order_id}/decline"): ('roles:manager,owner+perm:repairs.collect',),
    ("POST", "/api/v1/repair-orders/{repair_order_id}/warranty"): ('roles:inventory_manager,manager,owner+perm:repairs.manage',),
    ("POST", "/api/v1/repair-orders/{repair_order_id}/start"): ('roles:inventory_manager,manager,owner+perm:repairs.manage',),
    ("POST", "/api/v1/repair-orders/{repair_order_id}/ready"): ('roles:inventory_manager,manager,owner+perm:repairs.manage',),
    ("POST", "/api/v1/repair-orders/{repair_order_id}/collect"): ('roles:manager,owner+perm:repairs.collect',),
    ("POST", "/api/v1/repair-orders/{repair_order_id}/return-to-stock"): ('roles:inventory_manager,manager,owner+perm:repairs.manage',),
    ("POST", "/api/v1/repair-orders/{repair_order_id}/cancel"): ('roles:inventory_manager,manager,owner+perm:repairs.manage',),
    ("POST", "/api/v1/workspace/sample-products/clear"): ('roles:inventory_manager,manager,owner+perm:catalog.manage',),
}


def test_every_business_route_is_pinned():
    actual = _business_routes()
    missing = sorted(set(actual) - set(EXPECTED))
    stale = sorted(set(EXPECTED) - set(actual))
    assert not missing, (
        "New route(s) under a business prefix need a permission decision in EXPECTED: "
        f"{missing}"
    )
    assert not stale, f"EXPECTED lists route(s) that no longer exist: {stale}"


@pytest.mark.parametrize("key", sorted(EXPECTED))
def test_pinned_guard_matches(key):
    actual = _business_routes()
    assert key in actual, f"{key} is no longer routed"
    assert tuple(actual[key]) == EXPECTED[key], (
        f"{key[0]} {key[1]} guard changed: expected {EXPECTED[key]}, got {tuple(actual[key])}"
    )


def test_every_business_mutation_has_a_guard():
    unguarded = [
        (method, path)
        for method, path, guards, _auth in _routes()
        if _first_segment(path) in BUSINESS_PREFIXES
        and method in {"POST", "PUT", "PATCH", "DELETE"}
        and not guards
        and (method, path) not in UNAUTHENTICATED_BY_DESIGN
    ]
    assert not unguarded, f"mutating route(s) without a role/permission guard: {unguarded}"


def test_business_routes_require_authentication():
    anonymous = [
        (method, path)
        for method, path, guards, auth in _routes()
        if _first_segment(path) in BUSINESS_PREFIXES
        and not guards
        and not auth
        and (method, path) not in UNAUTHENTICATED_BY_DESIGN
    ]
    assert not anonymous, f"business route(s) with no session and no guard: {anonymous}"


def test_platform_admin_routes_use_the_platform_guard():
    missing = [
        (method, path)
        for method, path, _guards, auth in _routes()
        if path.startswith("/api/v1/admin/") and "platform" not in auth
    ]
    assert not missing, f"admin route(s) missing get_platform_admin: {missing}"


@pytest.mark.parametrize("prefix", sorted(PUBLIC_PREFIXES))
def test_public_routes_carry_no_role_guard(prefix):
    guarded = [
        (method, path, guards)
        for method, path, guards, _auth in _routes()
        if path.startswith(prefix) and guards
    ]
    assert not guarded, f"{prefix} is public by design ({PUBLIC_PREFIXES[prefix]}) but is guarded: {guarded}"


@pytest.mark.parametrize("prefix", sorted(MEMBER_PREFIXES))
def test_member_surfaces_require_a_login(prefix):
    anonymous = [
        (method, path)
        for method, path, guards, auth in _routes()
        if path.startswith(prefix) and not guards and not auth
    ]
    assert not anonymous, f"{prefix} ({MEMBER_PREFIXES[prefix]}) allows anonymous access: {anonymous}"
