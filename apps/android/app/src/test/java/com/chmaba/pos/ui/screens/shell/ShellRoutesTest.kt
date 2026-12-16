package com.chmaba.pos.ui.screens.shell

import com.chmaba.pos.ui.components.NavTab
import org.junit.Assert.assertEquals
import org.junit.Test

class ShellRoutesTest {
    @Test
    fun `bottom tabs map to the funnel routes`() {
        assertEquals("dashboard", routeKeyFor(NavTab.Home, null, null, null, null))
        assertEquals("pos", routeKeyFor(NavTab.Pos, null, null, null, null))
        assertEquals("orders", routeKeyFor(NavTab.Orders, null, null, null, null))
        assertEquals("more", routeKeyFor(NavTab.More, null, null, null, null))
    }

    @Test
    fun `a detail screen wins over the tab it was opened from`() {
        assertEquals("orders", routeKeyFor(NavTab.Home, null, "order-1", null, null))
        assertEquals("customers", routeKeyFor(NavTab.Home, null, null, "customer-1", null))
        assertEquals("products", routeKeyFor(NavTab.More, MoreDest.Products, null, null, "new"))
    }

    @Test
    fun `more destinations use the web route key`() {
        assertEquals("products", routeKeyFor(NavTab.More, MoreDest.Products, null, null, null))
        assertEquals("settings", routeKeyFor(NavTab.More, MoreDest.Settings, null, null, null))
        assertEquals("settings", routeKeyFor(NavTab.More, MoreDest.StoreDetails, null, null, null))
        assertEquals("help", routeKeyFor(NavTab.More, MoreDest.Help, null, null, null))
        assertEquals("expenses", routeKeyFor(NavTab.More, MoreDest.Expenses, null, null, null))
        assertEquals("bills", routeKeyFor(NavTab.More, MoreDest.Bills, null, null, null))
        assertEquals("repairs", routeKeyFor(NavTab.More, MoreDest.Repairs, null, null, null))
    }
}
