package com.chmaba.pos.data.repairs

import com.chmaba.pos.data.store.OrderDto
import com.google.gson.Gson
import com.google.gson.JsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Pins the repair-order request bodies and the job payload to the API's own
 * field names and workflow rules (docs/repair-order-plan.md).
 */
class RepairsContractTest {

    private val gson = Gson()

    private fun json(value: Any): JsonObject = gson.fromJson(gson.toJson(value), JsonObject::class.java)

    @Test
    fun `the intake body sends only what it has`() {
        val bare = json(RepairOrderCreateBody(deviceDescription = "MacBook Pro", issue = "No power"))
        assertEquals("MacBook Pro", bare.get("device_description").asString)
        assertEquals("No power", bare.get("issue").asString)
        assertFalse(bare.has("serial_number"))

        val withSerial = json(RepairOrderCreateBody(deviceDescription = "MacBook Pro", issue = "No power", serialNumber = "C02X"))
        assertEquals("C02X", withSerial.get("serial_number").asString)
    }

    @Test
    fun `a part line carries its product while labour does not`() {
        val part = json(RepairOrderLineBody(kind = "part", description = "Battery", quantity = "2", unitPrice = "120.00", productId = "11111111-2222-3333-4444-555555555555", serialNumber = "PART-1"))
        assertEquals("part", part.get("kind").asString)
        assertEquals("120.00", part.get("unit_price").asString)
        assertEquals("2", part.get("quantity").asString)
        assertEquals("11111111-2222-3333-4444-555555555555", part.get("product_id").asString)
        assertEquals("PART-1", part.get("serial_number").asString)

        val labour = json(RepairOrderLineBody(kind = "labour", description = "Board repair", quantity = "1", unitPrice = "80.00"))
        assertEquals("labour", labour.get("kind").asString)
        assertFalse(labour.has("product_id"))
        assertFalse(labour.has("serial_number"))
    }

    @Test
    fun `collecting sends the labour product and payment method`() {
        val body = json(RepairOrderCollectBody(labourProductId = "abc", paymentMethod = "card"))
        assertEquals("abc", body.get("labour_product_id").asString)
        assertEquals("card", body.get("payment_method").asString)
    }

    @Test
    fun `a job payload parses lines and events`() {
        val job = gson.fromJson(
            """
            {
              "id": "job-1",
              "job_number": "RO-000001",
              "device_description": "MacBook Pro",
              "issue": "No power",
              "status": "quoted",
              "shop_owned": true,
              "quote_total": "200.00",
              "customer_name": "Sokha",
              "lines": [
                {"id": "l1", "kind": "labour", "description": "Board repair", "quantity": "1", "unit_price": "80.00", "line_total": "80.00"},
                {"id": "l2", "kind": "part", "description": "Battery", "quantity": "1", "unit_price": "120.00", "line_total": "120.00", "product_id": "p1", "serial_number": "PART-9"}
              ],
              "events": [{"id": "e1", "from_status": "intake", "to_status": "quoted", "note": "Quote submitted"}]
            }
            """.trimIndent(),
            RepairOrderDto::class.java,
        )
        assertEquals("RO-000001", job.jobNumber)
        assertEquals("quoted", job.status)
        assertTrue(job.shopOwned)
        assertEquals("200.00", job.quoteTotal)
        assertEquals(2, job.lines.size)
        assertEquals("p1", job.lines[1].productId)
        assertEquals("PART-9", job.lines[1].serialNumber)
        assertEquals("intake", job.events[0].fromStatus)
        assertEquals("quoted", job.events[0].toStatus)
    }

    @Test
    fun `a pending invoice carries the QR payload the repair panel renders`() {
        val order = gson.fromJson(
            """
            {
              "id": "order-1",
              "order_number": "ORD-0001",
              "status": "payment_pending",
              "total": "66.00",
              "payments": [
                {"id": "pay-1", "provider": "chamabapay", "status": "pending", "qr_string": "KHQR-PAYLOAD"}
              ]
            }
            """.trimIndent(),
            OrderDto::class.java,
        )
        assertEquals("payment_pending", order.status)
        assertEquals("KHQR-PAYLOAD", order.payments.first().qrString)
    }

    @Test
    fun `a pending approval reply is recognised by its status`() {
        // The API answers a high-value approve with 202 and an approval_request
        // envelope instead of a job; the drawer detects it before reloading.
        val reply = gson.fromJson(
            """{"status":"pending_approval","approval_request":{"id":"req-1","action":"repair_quote"}}""",
            RepairOrderDto::class.java,
        )
        assertEquals("pending_approval", reply.status)
    }

    @Test
    fun `the workflow rules match the API`() {
        assertTrue(canEditRepairLines("intake"))
        assertTrue(canEditRepairLines("quoted"))
        assertFalse(canEditRepairLines("approved"))
        assertFalse(canEditRepairLines("ready"))
        assertTrue(canCancelRepair("ready"))
        assertFalse(canCancelRepair("collected"))
        assertFalse(canCancelRepair("cancelled"))
        assertFalse(canCancelRepair("declined"))
        assertEquals("In progress", repairStatusLabel("in_progress"))
        assertEquals("Ready", repairStatusLabel("ready"))
        assertEquals("Back in stock", repairStatusLabel("returned_to_stock"))
        assertEquals("Warranty", repairStatusLabel("warranty"))
    }
}
