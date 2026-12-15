package com.chmaba.pos.ui.screens.purchasing

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Which purchase-order lines can have their cost corrected, and what a valid correction is.
 *
 * The API only accepts a correction for a line with received units, so offering the action on an
 * unreceived line would be a button that always fails with 409.
 */
class LineCostCorrectionTest {

    private val received = PurchaseLine(
        name = "MacBook Pro",
        variant = "512GB",
        sku = "LAP-1",
        quantity = 1.0,
        unitCost = "1480.14",
        productId = "p-1",
        variantId = "v-1",
        receivedQuantity = 1.0,
    )

    private val unreceived = received.copy(receivedQuantity = 0.0)

    @Test
    fun onlyALineWithReceivedUnitsOffersACostCorrection() {
        assertTrue(canCorrectLineCost(received))
        assertFalse(canCorrectLineCost(unreceived))
        assertFalse(canCorrectLineCost(received.copy(productId = "")))
    }

    @Test
    fun aCorrectionIsNeverAnEmptyCost() {
        // Unlike the order form, a correction restates a figure the stock already carries.
        assertNotNull(correctedUnitCostProblem(""))
        assertNotNull(correctedUnitCostProblem("   "))
        assertNull(correctedUnitCostProblem("1300.00"))
        assertNull(correctedUnitCostProblem("0"))
        assertEquals("The unit cost has to be a number, or left empty.", correctedUnitCostProblem("free"))
        assertEquals("A unit cost cannot be negative.", correctedUnitCostProblem("-1"))
        assertEquals("Use at most two decimal places.", correctedUnitCostProblem("1300.005"))
    }

    @Test
    fun theSheetKeyIdentifiesTheLineByProductAndVariant() {
        assertEquals("p-1|v-1", purchaseLineKey(received))
        assertEquals("p-1|", purchaseLineKey(received.copy(variantId = null)))
        assertEquals(purchaseLineKey("p-1", "v-1"), purchaseLineKey(received))
    }
}
