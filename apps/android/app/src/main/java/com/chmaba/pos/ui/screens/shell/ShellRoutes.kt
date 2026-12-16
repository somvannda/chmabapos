package com.chmaba.pos.ui.screens.shell

import com.chmaba.pos.ui.components.NavTab

/**
 * The route key the funnel and the analytics registry understand.
 *
 * Mirrors the web's keys (`dashboard`, `pos`, `orders`, `products`, ...), so a
 * merchant's Android visit lands on the same stage as the same visit on the web.
 * Detail screens win over the tab: an open order is still the order route.
 */
internal fun routeKeyFor(
    tab: NavTab,
    moreDest: MoreDest?,
    openOrder: String?,
    openCustomer: String?,
    editingProduct: String?,
): String = when {
    editingProduct != null -> "products"
    openOrder != null -> "orders"
    openCustomer != null -> "customers"
    tab == NavTab.Home -> "dashboard"
    tab == NavTab.Pos -> "pos"
    tab == NavTab.Orders -> "orders"
    else -> when (moreDest) {
        MoreDest.Products -> "products"
        MoreDest.Categories -> "categories"
        MoreDest.Customers -> "customers"
        MoreDest.Inventory -> "inventory"
        MoreDest.Purchasing -> "purchasing"
        MoreDest.Suppliers -> "suppliers"
        MoreDest.Repairs -> "repairs"
        MoreDest.Expenses -> "expenses"
        MoreDest.Bills -> "bills"
        MoreDest.Reports -> "reports"
        MoreDest.Team -> "team"
        MoreDest.Activity -> "activity"
        MoreDest.Billing -> "billing"
        MoreDest.Settings, MoreDest.StoreDetails -> "settings"
        MoreDest.Help -> "help"
        null -> "more"
    }
}
