package com.chmaba.pos.ui.screens.purchasing

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

/**
 * Rules for editing an open purchase order on the till.
 *
 * An open order can change supplier, note, ordered quantity and unreceived cost. A line that has
 * already received units cannot drop below that quantity and its cost is corrected from the order
 * detail instead.
 */
class PurchaseOrderEditTest {

    private fun order(status: PurchaseStatus) = PurchaseOrder(
        id = "po-1",
        reference = "PO-001",
        supplier = "Supplier",
        lineCount = 1,
        date = "25 Dec",
        status = status,
        total = "-",
    )

    @Test
    fun onlyOpenAndPartiallyReceivedOrdersCanBeEdited() {
        assertEquals(true, canEditOrder(order(PurchaseStatus.Open)))
        assertEquals(true, canEditOrder(order(PurchaseStatus.Partial)))
        assertEquals(false, canEditOrder(order(PurchaseStatus.Received)))
        assertEquals(false, canEditOrder(order(PurchaseStatus.Cancelled)))
        assertEquals(false, canEditOrder(order(PurchaseStatus.Draft)))
    }

    @Test
    fun anEditedLineCannotDropBelowWhatAlreadyArrived() {
        val received = PoEditLine(
            key = "p-1|v-1",
            productId = "p-1",
            variantId = "v-1",
            name = "Laptop",
            variant = "512GB",
            quantity = "1",
            unitCost = "1480.14",
            receivedQuantity = 2.0,
        )
        assertNotNull(editLinesProblem(listOf(received)))
        assertNull(editLinesProblem(listOf(received.copy(quantity = "2"))))
        assertNull(editLinesProblem(listOf(received.copy(quantity = "3"))))
        assertNotNull(editLinesProblem(listOf(received.copy(quantity = "abc"))))
        assertNotNull(editLinesProblem(listOf(received.copy(unitCost = "-1"))))
        assertNotNull(editLinesProblem(emptyList()))
    }

    @Test
    fun convertingEditedLinesKeepsTheVariantAndReceivedQuantity() {
        val lines = editLinesToPoLines(
            listOf(
                PoEditLine(
                    key = "p-1|v-1",
                    productId = "p-1",
                    variantId = "v-1",
                    name = "Laptop",
                    variant = "512GB",
                    quantity = "3",
                    unitCost = " 1300.50 ",
                    receivedQuantity = 2.0,
                ),
            ),
        )
        assertEquals(1, lines.size)
        assertEquals("v-1", lines[0].variantId)
        assertEquals(3, lines[0].quantity)
        assertEquals("1300.50", lines[0].unitCost)
        assertEquals(2.0, lines[0].receivedQuantity, 0.0)
    }
}
