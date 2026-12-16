package com.chmaba.pos.data.expenses

import com.google.gson.Gson
import com.google.gson.JsonElement
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Pins the expense create body and the profit-and-loss payload to the API's own
 * field names. A renamed key would not be a type error: the API would either
 * silently ignore a cost field or return null for a line of the statement.
 */
class ExpensesContractTest {

    private val gson = Gson()

    private val body = ExpenseCreateBody(
        spentOn = "2026-12-15",
        amount = "120.50",
        categoryId = "11111111-2222-3333-4444-555555555555",
        taxAmount = "10.50",
        payee = "Landlord",
        paymentMethod = "khqr",
        reference = "INV-9",
        note = "December rent",
        recurrence = "monthly",
        recurrenceEndOn = "2027-12-15",
        submit = true,
    )

    private fun golden(name: String): String {
        val stream = javaClass.classLoader?.getResourceAsStream(name)
            ?: error("$name is missing from the test resources")
        return stream.bufferedReader().use { it.readText() }
    }

    @Test
    fun theCreateBodyIsExactlyTheGolden() {
        val sent: JsonElement = gson.fromJson(gson.toJson(body), JsonElement::class.java)
        val pinned: JsonElement = gson.fromJson(golden("android-expense-body.json"), JsonElement::class.java)
        assertEquals(pinned, sent)
    }

    @Test
    fun aPlainExpenseOmitsWhatItDoesNotHave() {
        val bare = ExpenseCreateBody(
            spentOn = "2026-12-15",
            amount = "5.00",
            categoryId = "cat-1",
        )
        val json = gson.toJson(bare)
        assertFalse(json.contains("\"payee\""))
        assertFalse(json.contains("\"recurrence_end_on\""))
        assertTrue(json.contains("\"spent_on\":\"2026-12-15\""))
        assertTrue(json.contains("\"recurrence\":\"none\""))
        assertTrue(json.contains("\"submit\":true"))
    }

    @Test
    fun theProfitLossPayloadUsesTheSnakeCaseFieldsTheApiSends() {
        val raw = """
            {
              "from_date": "2026-12-01",
              "to_date": "2026-12-15",
              "currency_code": "USD",
              "gross_sales": "220.00",
              "refunds": "0.00",
              "net_revenue": "220.00",
              "cost_of_goods": "80.00",
              "gross_profit": "140.00",
              "gross_margin_percent": 63.64,
              "warranty_claims": "12.00",
              "warranty_supplier_credits": "5.00",
              "write_offs": "8.00",
              "contribution_profit": "125.00",
              "contribution_margin_percent": 56.82,
              "expenses_total": "30.00",
              "accrued_bills": "0.00",
              "accrued_bill_count": 0,
              "net_profit": "95.00",
              "net_margin_percent": 43.18,
              "expense_count": 1,
              "by_category": [
                {"category_id": "cat-1", "category_name": "Rent", "amount": "30.00", "count": 1, "share_percent": 100.0}
              ],
              "by_vendor": [{"payee": "Landlord", "amount": "30.00", "count": 1}],
              "by_payment_method": [{"method": "cash", "amount": "30.00", "count": 1}],
              "series": [
                {"period": "2026-12-15", "label": "2026-12-15", "revenue": "220.00", "cost_of_goods": "80.00", "warranty_claims": "12.00", "warranty_supplier_credits": "5.00", "write_offs": "8.00", "expenses": "30.00", "accrued_bills": "0.00", "net_profit": "95.00"}
              ],
              "series_granularity": "day",
              "previous": {
                "from_date": "2026-11-16", "to_date": "2026-11-30", "revenue": "0.00",
                "cost_of_goods": "0.00", "gross_profit": "0.00", "warranty_claims": "0.00",
                "warranty_supplier_credits": "0.00", "write_offs": "0.00", "contribution_profit": "0.00", "expenses": "0.00", "accrued_bills": "0.00", "net_profit": "0.00"
              }
            }
        """.trimIndent()
        val parsed = gson.fromJson(raw, ProfitLossDto::class.java)
        assertEquals("220.00", parsed.netRevenue)
        assertEquals("80.00", parsed.costOfGoods)
        assertEquals("12.00", parsed.warrantyClaims)
        assertEquals("5.00", parsed.warrantySupplierCredits)
        assertEquals("8.00", parsed.writeOffs)
        assertEquals("125.00", parsed.contributionProfit)
        assertEquals(56.82, parsed.contributionMarginPercent, 0.001)
        assertEquals("30.00", parsed.expensesTotal)
        assertEquals("0.00", parsed.accruedBills)
        assertEquals(0, parsed.accruedBillCount)
        assertEquals("95.00", parsed.netProfit)
        assertEquals(63.64, parsed.grossMarginPercent, 0.001)
        assertEquals(1, parsed.expenseCount)
        assertEquals("Rent", parsed.byCategory.single().categoryName)
        assertEquals(100.0, parsed.byCategory.single().sharePercent, 0.001)
        assertEquals("Landlord", parsed.byVendor.single().payee)
        assertEquals("2026-12-15", parsed.series.single().period)
        assertEquals("12.00", parsed.series.single().warrantyClaims)
        assertEquals("2026-11-16", parsed.previous?.fromDate)
    }

    @Test
    fun theBudgetAndCashFlowPayloadsUseTheSnakeCaseFieldsTheApiSends() {
        val budget = gson.fromJson(
            """
            {
              "month": "2026-12", "from_date": "2026-12-01", "to_date": "2026-12-31",
              "currency_code": "USD", "total_budget": "400.00", "total_actual": "290.00",
              "unallocated_actual": "40.00", "over_budget": true,
              "rows": [
                {"category_id": "rent", "category_name": "Rent", "amount": "300.00", "actual": "120.00",
                 "variance": "180.00", "variance_percent": 40.0, "over_budget": false, "is_active": true}
              ]
            }
            """.trimIndent(),
            ExpenseBudgetReportDto::class.java,
        )
        assertEquals("400.00", budget.totalBudget)
        assertEquals("290.00", budget.totalActual)
        assertEquals("40.00", budget.unallocatedActual)
        assertEquals(true, budget.overBudget)
        assertEquals("Rent", budget.rows.single().categoryName)
        assertEquals("120.00", budget.rows.single().actual)

        val cash = gson.fromJson(
            """
            {
              "from_date": "2026-12-01", "to_date": "2026-12-15", "currency_code": "USD",
              "cash_sales": "220.00", "cash_refunds": "20.00", "cash_expenses": "15.00",
              "cash_buybacks": "25.00", "cash_in": "220.00", "cash_out": "60.00", "net_cash": "160.00",
              "series": [{"date": "2026-12-15", "cash_in": "220.00", "cash_out": "60.00", "net_cash": "160.00"}],
              "previous": {
                "from_date": "2026-11-16", "to_date": "2026-11-30", "cash_sales": "0.00",
                "cash_refunds": "0.00", "cash_expenses": "0.00", "cash_buybacks": "0.00",
                "cash_in": "0.00", "cash_out": "0.00", "net_cash": "0.00"
              }
            }
            """.trimIndent(),
            CashFlowReportDto::class.java,
        )
        assertEquals("220.00", cash.cashIn)
        assertEquals("60.00", cash.cashOut)
        assertEquals("160.00", cash.netCash)
        assertEquals("15.00", cash.cashExpenses)
        assertEquals("2026-12-15", cash.series.single().date)
        assertEquals("2026-11-16", cash.previous?.fromDate)
    }

    @Test
    fun theBudgetSetBodyMatchesTheApiFieldNames() {
        val body = ExpenseBudgetSetBody(
            month = "2026-12",
            items = listOf(ExpenseBudgetItemBody("rent", "300.00"), ExpenseBudgetItemBody("utilities", "0")),
        )
        assertEquals(
            """{"month":"2026-12","items":[{"category_id":"rent","amount":"300.00"},{"category_id":"utilities","amount":"0"}]}""",
            gson.toJson(body),
        )
    }

    @Test
    fun theStatusesTheApiWritesMapToTheRowsTheScreenDraws() {        assertEquals(ExpenseStatus.Posted, ExpenseStatus.of("posted"))
        assertEquals(ExpenseStatus.Pending, ExpenseStatus.of("pending"))
        assertEquals(ExpenseStatus.Draft, ExpenseStatus.of("draft"))
        assertEquals(ExpenseStatus.Rejected, ExpenseStatus.of("rejected"))
        assertEquals(ExpenseStatus.Void, ExpenseStatus.of("void"))
        assertEquals(ExpenseStatus.Draft, ExpenseStatus.of(null))
    }

    @Test
    fun archivedCategoriesAreNotOfferedForNewExpenses() {
        val rows = listOf(
            ExpenseCategoryDto(id = "a", name = "Rent", isActive = true),
            ExpenseCategoryDto(id = "b", name = "Old", isActive = false),
        )
        assertEquals(listOf("Rent"), rows.activeCategories().map { it.name })
        val allArchived = listOf(ExpenseCategoryDto(id = "b", name = "Old", isActive = false))
        assertEquals(listOf("Old"), allArchived.activeCategories().map { it.name })
    }
}
