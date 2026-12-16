package com.chmaba.pos.data.bills

import com.google.gson.Gson
import com.google.gson.JsonElement
import org.junit.Assert.assertEquals
import org.junit.Test

/** Pins the bill body and due-report payload to the API's own field names. */
class BillsContractTest {

    private val gson = Gson()

    private val body = SupplierBillCreateBody(
        vendorName = "Paper Co",
        categoryId = "cat-1",
        invoiceNumber = "INV-9",
        issuedOn = "2026-12-01",
        dueOn = "2026-12-15",
        amount = "100.00",
        taxAmount = "10.00",
        notes = "Stationery",
    )

    @Test
    fun theBillCreateBodyMatchesTheGolden() {
        val stream = javaClass.classLoader?.getResourceAsStream("android-bill-body.json")
            ?: error("android-bill-body.json is missing from the test resources")
        val golden = stream.bufferedReader().use { it.readText() }
        val sent: JsonElement = gson.fromJson(gson.toJson(body), JsonElement::class.java)
        val pinned: JsonElement = gson.fromJson(golden, JsonElement::class.java)
        assertEquals(pinned, sent)
    }

    @Test
    fun theBillsDuePayloadUsesTheSnakeCaseFieldsTheApiSends() {
        val parsed = gson.fromJson(
            """
            {
              "as_of_date": "2026-12-16", "horizon_days": 30, "currency_code": "USD",
              "total_open": "150.00", "open_count": 2, "total_overdue": "50.00", "overdue_count": 1,
              "total_due_soon": "100.00", "due_soon_count": 1,
              "aging": [{"label": "1-30 days", "amount": "50.00", "count": 1}],
              "by_vendor": [{"vendor_name": "Late Vendor, Ltd", "open_total": "50.00", "overdue_total": "50.00", "count": 1}],
              "bills": [{
                "id": "b1", "store_id": "s1", "store_name": "Main", "supplier_id": null,
                "vendor_name": "Late Vendor, Ltd", "category_id": "cat-1", "category_name": "Rent",
                "invoice_number": "INV-2", "issued_on": "2026-11-06", "due_on": "2026-12-06",
                "amount": "50.00", "tax_amount": "0.00", "currency_code": "USD", "status": "open",
                "paid_on": null, "payment_method": null, "expense_id": null, "notes": null,
                "days_overdue": 10, "is_overdue": true, "created_at": "2026-11-06T00:00:00Z"
              }]
            }
            """.trimIndent(),
            BillsDueReportDto::class.java,
        )
        assertEquals("150.00", parsed.totalOpen)
        assertEquals(2, parsed.openCount)
        assertEquals("50.00", parsed.totalOverdue)
        assertEquals("1-30 days", parsed.aging.single().label)
        assertEquals("Late Vendor, Ltd", parsed.byVendor.single().vendorName)
        val bill = parsed.bills.single()
        assertEquals("Late Vendor, Ltd", bill.vendorName)
        assertEquals(10, bill.daysOverdue)
        assertEquals(true, bill.isOverdue)
        assertEquals("Rent", bill.categoryName)
        assertEquals(BillState.Overdue, BillState.of(bill))
    }
}
