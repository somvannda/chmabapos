package com.chmaba.pos.ui.screens.purchasing

import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * The status strings the API writes, mapped to the screen's states.
 *
 * `receive_purchase` writes `partially_received`, which the old mapping did not know and turned
 * into Draft - hiding a half-arrived order from the Partial filter.
 */
class PurchaseStatusTest {

    @Test
    fun aPartlyReceivedOrderIsPartialNotDraft() {
        assertEquals(PurchaseStatus.Partial, purchaseStatusOf("partially_received"))
        assertEquals(PurchaseStatus.Partial, purchaseStatusOf("partial"))
    }

    @Test
    fun theOtherApiStatusesMapToTheirOwnState() {
        assertEquals(PurchaseStatus.Open, purchaseStatusOf("ordered"))
        assertEquals(PurchaseStatus.Open, purchaseStatusOf("open"))
        assertEquals(PurchaseStatus.Received, purchaseStatusOf("received"))
        assertEquals(PurchaseStatus.Cancelled, purchaseStatusOf("cancelled"))
        assertEquals(PurchaseStatus.Draft, purchaseStatusOf(null))
    }
}
