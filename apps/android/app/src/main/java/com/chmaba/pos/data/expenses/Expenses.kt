package com.chmaba.pos.data.expenses

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.chmaba.pos.data.orders.Session
import com.chmaba.pos.data.plans.ApiClient
import com.chmaba.pos.data.readableMessage
import com.chmaba.pos.data.reports.ReportPeriod
import com.chmaba.pos.data.store.LoadState
import com.google.gson.annotations.SerializedName
import kotlinx.coroutines.launch
import okhttp3.MultipartBody
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.Header
import retrofit2.http.Multipart
import retrofit2.http.PATCH
import retrofit2.http.POST
import retrofit2.http.PUT
import retrofit2.http.Part
import retrofit2.http.Path
import retrofit2.http.Query

/**
 * Operating expenses and profit & loss, mirroring the web's expense ledger.
 *
 * A purchase order is deliberately absent: stock is an asset, and its cost reaches
 * profit & loss as cost of goods when the unit is sold.
 */

// ---------------------------------------------------------------- payloads

data class ExpenseCategoryDto(
    @SerializedName("id") val id: String = "",
    @SerializedName("name") val name: String = "",
    @SerializedName("is_active") val isActive: Boolean = true,
    @SerializedName("expense_count") val expenseCount: Int = 0,
)

data class ExpenseCategoryCreateBody(
    @SerializedName("name") val name: String,
)

data class ExpenseCategoryUpdateBody(
    @SerializedName("name") val name: String? = null,
    @SerializedName("is_active") val isActive: Boolean? = null,
)

data class ExpenseDto(
    @SerializedName("id") val id: String = "",
    @SerializedName("store_id") val storeId: String? = null,
    @SerializedName("store_name") val storeName: String? = null,
    @SerializedName("category_id") val categoryId: String = "",
    @SerializedName("category_name") val categoryName: String = "Uncategorized",
    @SerializedName("spent_on") val spentOn: String = "",
    @SerializedName("amount") val amount: String = "0.00",
    @SerializedName("tax_amount") val taxAmount: String = "0.00",
    @SerializedName("currency_code") val currencyCode: String = "USD",
    @SerializedName("payee") val payee: String? = null,
    @SerializedName("payment_method") val paymentMethod: String = "cash",
    @SerializedName("reference") val reference: String? = null,
    @SerializedName("note") val note: String? = null,
    @SerializedName("receipt_url") val receiptUrl: String? = null,
    @SerializedName("status") val status: String = "posted",
    @SerializedName("recurrence") val recurrence: String = "none",
    @SerializedName("next_due_on") val nextDueOn: String? = null,
    @SerializedName("recurrence_end_on") val recurrenceEndOn: String? = null,
    @SerializedName("source_expense_id") val sourceExpenseId: String? = null,
    @SerializedName("created_by") val createdBy: String = "",
    @SerializedName("created_by_name") val createdByName: String? = null,
    @SerializedName("created_at") val createdAt: String? = null,
)

data class ExpenseSummaryDto(
    @SerializedName("posted_total") val postedTotal: String = "0.00",
    @SerializedName("pending_total") val pendingTotal: String = "0.00",
    @SerializedName("draft_total") val draftTotal: String = "0.00",
    @SerializedName("posted_count") val postedCount: Int = 0,
    @SerializedName("pending_count") val pendingCount: Int = 0,
    @SerializedName("draft_count") val draftCount: Int = 0,
    @SerializedName("count") val count: Int = 0,
)

data class ExpenseListDto(
    @SerializedName("items") val items: List<ExpenseDto> = emptyList(),
    @SerializedName("summary") val summary: ExpenseSummaryDto = ExpenseSummaryDto(),
    @SerializedName("has_more") val hasMore: Boolean = false,
)

/**
 * Mirrors `ExpenseCreateRequest`. Amount is a decimal string because the API serialises
 * Decimal as a string; a Double here would drift on KHR-sized figures.
 *
 * `storeId` is omitted by Gson when null, and the API reads an absent key as "this store".
 */
data class ExpenseCreateBody(
    @SerializedName("spent_on") val spentOn: String,
    @SerializedName("amount") val amount: String,
    @SerializedName("category_id") val categoryId: String,
    @SerializedName("tax_amount") val taxAmount: String = "0",
    @SerializedName("payee") val payee: String? = null,
    @SerializedName("payment_method") val paymentMethod: String = "cash",
    @SerializedName("reference") val reference: String? = null,
    @SerializedName("note") val note: String? = null,
    @SerializedName("receipt_url") val receiptUrl: String? = null,
    @SerializedName("recurrence") val recurrence: String = "none",
    @SerializedName("recurrence_end_on") val recurrenceEndOn: String? = null,
    @SerializedName("submit") val submit: Boolean = true,
)

/**
 * Mirrors `ExpenseUpdateRequest`. Empty strings clear the optional text fields: the
 * route stores `value.strip() or None` when a key is present, while an absent key is
 * left alone, and Gson omits nulls.
 */
data class ExpenseUpdateBody(
    @SerializedName("spent_on") val spentOn: String,
    @SerializedName("amount") val amount: String,
    @SerializedName("category_id") val categoryId: String,
    @SerializedName("tax_amount") val taxAmount: String,
    @SerializedName("payee") val payee: String,
    @SerializedName("payment_method") val paymentMethod: String,
    @SerializedName("reference") val reference: String,
    @SerializedName("note") val note: String,
    @SerializedName("receipt_url") val receiptUrl: String? = null,
    @SerializedName("recurrence") val recurrence: String,
    @SerializedName("recurrence_end_on") val recurrenceEndOn: String? = null,
    @SerializedName("submit") val submit: Boolean = false,
)

/** Mirrors `MediaAssetRead`: the upload route answers the stored asset's URL. */
data class MediaAssetDto(
    @SerializedName("id") val id: String = "",
    @SerializedName("url") val url: String = "",
    @SerializedName("content_type") val contentType: String? = null,
    @SerializedName("byte_size") val byteSize: Int = 0,
    @SerializedName("original_filename") val originalFilename: String? = null,
)

// ---------------------------------------------------------------- profit & loss

data class ProfitLossPointDto(
    @SerializedName("period") val period: String = "",
    @SerializedName("label") val label: String = "",
    @SerializedName("revenue") val revenue: String = "0.00",
    @SerializedName("cost_of_goods") val costOfGoods: String = "0.00",
    @SerializedName("warranty_claims") val warrantyClaims: String = "0.00",
    @SerializedName("warranty_supplier_credits") val warrantySupplierCredits: String = "0.00",
    @SerializedName("write_offs") val writeOffs: String = "0.00",
    @SerializedName("expenses") val expenses: String = "0.00",
    @SerializedName("accrued_bills") val accruedBills: String = "0.00",
    @SerializedName("net_profit") val netProfit: String = "0.00",
)

data class ProfitLossCategoryDto(
    @SerializedName("category_id") val categoryId: String? = null,
    @SerializedName("category_name") val categoryName: String = "",
    @SerializedName("amount") val amount: String = "0.00",
    @SerializedName("count") val count: Int = 0,
    @SerializedName("share_percent") val sharePercent: Double = 0.0,
)

data class ProfitLossVendorDto(
    @SerializedName("payee") val payee: String = "",
    @SerializedName("amount") val amount: String = "0.00",
    @SerializedName("count") val count: Int = 0,
)

data class ProfitLossMethodDto(
    @SerializedName("method") val method: String = "",
    @SerializedName("amount") val amount: String = "0.00",
    @SerializedName("count") val count: Int = 0,
)

data class ProfitLossComparisonDto(
    @SerializedName("from_date") val fromDate: String = "",
    @SerializedName("to_date") val toDate: String = "",
    @SerializedName("revenue") val revenue: String = "0.00",
    @SerializedName("cost_of_goods") val costOfGoods: String = "0.00",
    @SerializedName("gross_profit") val grossProfit: String = "0.00",
    @SerializedName("warranty_claims") val warrantyClaims: String = "0.00",
    @SerializedName("warranty_supplier_credits") val warrantySupplierCredits: String = "0.00",
    @SerializedName("write_offs") val writeOffs: String = "0.00",
    @SerializedName("contribution_profit") val contributionProfit: String = "0.00",
    @SerializedName("expenses") val expenses: String = "0.00",
    @SerializedName("accrued_bills") val accruedBills: String = "0.00",
    @SerializedName("net_profit") val netProfit: String = "0.00",
)

data class ProfitLossDto(
    @SerializedName("from_date") val fromDate: String = "",
    @SerializedName("to_date") val toDate: String = "",
    @SerializedName("currency_code") val currencyCode: String = "USD",
    @SerializedName("gross_sales") val grossSales: String = "0.00",
    @SerializedName("refunds") val refunds: String = "0.00",
    @SerializedName("net_revenue") val netRevenue: String = "0.00",
    @SerializedName("cost_of_goods") val costOfGoods: String = "0.00",
    @SerializedName("gross_profit") val grossProfit: String = "0.00",
    @SerializedName("gross_margin_percent") val grossMarginPercent: Double = 0.0,
    @SerializedName("warranty_claims") val warrantyClaims: String = "0.00",
    @SerializedName("warranty_supplier_credits") val warrantySupplierCredits: String = "0.00",
    @SerializedName("write_offs") val writeOffs: String = "0.00",
    @SerializedName("contribution_profit") val contributionProfit: String = "0.00",
    @SerializedName("contribution_margin_percent") val contributionMarginPercent: Double = 0.0,
    @SerializedName("expenses_total") val expensesTotal: String = "0.00",
    @SerializedName("accrued_bills") val accruedBills: String = "0.00",
    @SerializedName("accrued_bill_count") val accruedBillCount: Int = 0,
    @SerializedName("net_profit") val netProfit: String = "0.00",
    @SerializedName("net_margin_percent") val netMarginPercent: Double = 0.0,
    @SerializedName("expense_count") val expenseCount: Int = 0,
    @SerializedName("by_category") val byCategory: List<ProfitLossCategoryDto> = emptyList(),
    @SerializedName("by_vendor") val byVendor: List<ProfitLossVendorDto> = emptyList(),
    @SerializedName("by_payment_method") val byPaymentMethod: List<ProfitLossMethodDto> = emptyList(),
    @SerializedName("series") val series: List<ProfitLossPointDto> = emptyList(),
    @SerializedName("series_granularity") val seriesGranularity: String = "day",
    @SerializedName("previous") val previous: ProfitLossComparisonDto? = null,
)

// ---------------------------------------------------------------- budgets

data class ExpenseBudgetRowDto(
    @SerializedName("category_id") val categoryId: String = "",
    @SerializedName("category_name") val categoryName: String = "",
    @SerializedName("amount") val amount: String = "0.00",
    @SerializedName("actual") val actual: String = "0.00",
    @SerializedName("variance") val variance: String = "0.00",
    @SerializedName("variance_percent") val variancePercent: Double = 0.0,
    @SerializedName("over_budget") val overBudget: Boolean = false,
    @SerializedName("is_active") val isActive: Boolean = true,
)

data class ExpenseBudgetReportDto(
    @SerializedName("month") val month: String = "",
    @SerializedName("from_date") val fromDate: String = "",
    @SerializedName("to_date") val toDate: String = "",
    @SerializedName("currency_code") val currencyCode: String = "USD",
    @SerializedName("total_budget") val totalBudget: String = "0.00",
    @SerializedName("total_actual") val totalActual: String = "0.00",
    @SerializedName("unallocated_actual") val unallocatedActual: String = "0.00",
    @SerializedName("over_budget") val overBudget: Boolean = false,
    @SerializedName("rows") val rows: List<ExpenseBudgetRowDto> = emptyList(),
)

data class ExpenseBudgetItemBody(
    @SerializedName("category_id") val categoryId: String,
    @SerializedName("amount") val amount: String,
)

data class ExpenseBudgetSetBody(
    @SerializedName("month") val month: String,
    @SerializedName("items") val items: List<ExpenseBudgetItemBody>,
)

// ---------------------------------------------------------------- cash flow

data class CashFlowPointDto(
    @SerializedName("date") val date: String = "",
    @SerializedName("cash_in") val cashIn: String = "0.00",
    @SerializedName("cash_out") val cashOut: String = "0.00",
    @SerializedName("net_cash") val netCash: String = "0.00",
)

data class CashFlowComparisonDto(
    @SerializedName("from_date") val fromDate: String = "",
    @SerializedName("to_date") val toDate: String = "",
    @SerializedName("cash_sales") val cashSales: String = "0.00",
    @SerializedName("cash_refunds") val cashRefunds: String = "0.00",
    @SerializedName("cash_expenses") val cashExpenses: String = "0.00",
    @SerializedName("cash_buybacks") val cashBuybacks: String = "0.00",
    @SerializedName("cash_in") val cashIn: String = "0.00",
    @SerializedName("cash_out") val cashOut: String = "0.00",
    @SerializedName("net_cash") val netCash: String = "0.00",
)

data class CashFlowReportDto(
    @SerializedName("from_date") val fromDate: String = "",
    @SerializedName("to_date") val toDate: String = "",
    @SerializedName("currency_code") val currencyCode: String = "USD",
    @SerializedName("cash_sales") val cashSales: String = "0.00",
    @SerializedName("cash_refunds") val cashRefunds: String = "0.00",
    @SerializedName("cash_expenses") val cashExpenses: String = "0.00",
    @SerializedName("cash_buybacks") val cashBuybacks: String = "0.00",
    @SerializedName("cash_in") val cashIn: String = "0.00",
    @SerializedName("cash_out") val cashOut: String = "0.00",
    @SerializedName("net_cash") val netCash: String = "0.00",
    @SerializedName("series") val series: List<CashFlowPointDto> = emptyList(),
    @SerializedName("previous") val previous: CashFlowComparisonDto? = null,
)

// ---------------------------------------------------------------- consolidated (all stores)

data class ConsolidatedStoreProfitLossDto(
    @SerializedName("store_id") val storeId: String = "",
    @SerializedName("store_name") val storeName: String = "",
    @SerializedName("currency_code") val currencyCode: String = "USD",
    @SerializedName("revenue") val revenue: String = "0.00",
    @SerializedName("cost_of_goods") val costOfGoods: String = "0.00",
    @SerializedName("gross_profit") val grossProfit: String = "0.00",
    @SerializedName("warranty_claims") val warrantyClaims: String = "0.00",
    @SerializedName("warranty_supplier_credits") val warrantySupplierCredits: String = "0.00",
    @SerializedName("write_offs") val writeOffs: String = "0.00",
    @SerializedName("contribution_profit") val contributionProfit: String = "0.00",
    @SerializedName("expenses") val expenses: String = "0.00",
    @SerializedName("accrued_bills") val accruedBills: String = "0.00",
    @SerializedName("net_profit") val netProfit: String = "0.00",
)

data class ConsolidatedProfitLossDto(
    @SerializedName("from_date") val fromDate: String = "",
    @SerializedName("to_date") val toDate: String = "",
    @SerializedName("base_currency_code") val baseCurrencyCode: String = "USD",
    @SerializedName("stores_count") val storesCount: Int = 0,
    @SerializedName("revenue") val revenue: String = "0.00",
    @SerializedName("cost_of_goods") val costOfGoods: String = "0.00",
    @SerializedName("gross_profit") val grossProfit: String = "0.00",
    @SerializedName("warranty_claims") val warrantyClaims: String = "0.00",
    @SerializedName("warranty_supplier_credits") val warrantySupplierCredits: String = "0.00",
    @SerializedName("write_offs") val writeOffs: String = "0.00",
    @SerializedName("contribution_profit") val contributionProfit: String = "0.00",
    @SerializedName("store_expenses") val storeExpenses: String = "0.00",
    @SerializedName("company_expenses") val companyExpenses: String = "0.00",
    @SerializedName("expenses_total") val expensesTotal: String = "0.00",
    @SerializedName("accrued_bills") val accruedBills: String = "0.00",
    @SerializedName("net_profit") val netProfit: String = "0.00",
    @SerializedName("per_store") val perStore: List<ConsolidatedStoreProfitLossDto> = emptyList(),
)

data class ConsolidatedStoreCashFlowDto(
    @SerializedName("store_id") val storeId: String = "",
    @SerializedName("store_name") val storeName: String = "",
    @SerializedName("currency_code") val currencyCode: String = "USD",
    @SerializedName("cash_sales") val cashSales: String = "0.00",
    @SerializedName("cash_refunds") val cashRefunds: String = "0.00",
    @SerializedName("cash_expenses") val cashExpenses: String = "0.00",
    @SerializedName("cash_buybacks") val cashBuybacks: String = "0.00",
    @SerializedName("cash_in") val cashIn: String = "0.00",
    @SerializedName("cash_out") val cashOut: String = "0.00",
    @SerializedName("net_cash") val netCash: String = "0.00",
)

data class ConsolidatedCashFlowDto(
    @SerializedName("from_date") val fromDate: String = "",
    @SerializedName("to_date") val toDate: String = "",
    @SerializedName("base_currency_code") val baseCurrencyCode: String = "USD",
    @SerializedName("stores_count") val storesCount: Int = 0,
    @SerializedName("cash_sales") val cashSales: String = "0.00",
    @SerializedName("cash_refunds") val cashRefunds: String = "0.00",
    @SerializedName("cash_expenses") val cashExpenses: String = "0.00",
    @SerializedName("cash_buybacks") val cashBuybacks: String = "0.00",
    @SerializedName("cash_in") val cashIn: String = "0.00",
    @SerializedName("cash_out") val cashOut: String = "0.00",
    @SerializedName("net_cash") val netCash: String = "0.00",
    @SerializedName("per_store") val perStore: List<ConsolidatedStoreCashFlowDto> = emptyList(),
)

// ---------------------------------------------------------------- transport

interface ExpensesApi {
    @GET("expense-categories")
    suspend fun categories(
        @Header("Authorization") bearer: String,
        @Query("include_archived") includeArchived: Boolean = false,
    ): List<ExpenseCategoryDto>

    @POST("expense-categories")
    suspend fun createCategory(
        @Header("Authorization") bearer: String,
        @Body body: ExpenseCategoryCreateBody,
    ): ExpenseCategoryDto

    @PATCH("expense-categories/{id}")
    suspend fun updateCategory(
        @Header("Authorization") bearer: String,
        @Path("id") id: String,
        @Body body: ExpenseCategoryUpdateBody,
    ): ExpenseCategoryDto

    @DELETE("expense-categories/{id}")
    suspend fun deleteCategory(
        @Header("Authorization") bearer: String,
        @Path("id") id: String,
    ): Map<String, Any>

    @GET("expenses")
    suspend fun expenses(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") storeId: String,
        @Query("from_date") fromDate: String? = null,
        @Query("to_date") toDate: String? = null,
        @Query("status") status: String? = null,
        @Query("search") search: String? = null,
        @Query("limit") limit: Int = 100,
        @Query("offset") offset: Int = 0,
    ): ExpenseListDto

    @POST("expenses")
    suspend fun createExpense(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") storeId: String,
        @Body body: ExpenseCreateBody,
    ): ExpenseDto

    @PATCH("expenses/{id}")
    suspend fun updateExpense(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") storeId: String,
        @Path("id") id: String,
        @Body body: ExpenseUpdateBody,
    ): ExpenseDto

    @DELETE("expenses/{id}")
    suspend fun deleteExpense(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") storeId: String,
        @Path("id") id: String,
    ): Map<String, Any>

    @POST("expenses/{id}/submit")
    suspend fun submitExpense(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") storeId: String,
        @Path("id") id: String,
    ): ExpenseDto

    @POST("expenses/{id}/void")
    suspend fun voidExpense(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") storeId: String,
        @Path("id") id: String,
    ): ExpenseDto

    @GET("reports/profit-loss")
    suspend fun profitLoss(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") storeId: String,
        @Query("from_date") fromDate: String? = null,
        @Query("to_date") toDate: String? = null,
        @Query("compare") compare: Boolean = true,
    ): ProfitLossDto

    @GET("expense-budgets")
    suspend fun budget(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") storeId: String,
        @Query("month") month: String,
    ): ExpenseBudgetReportDto

    @PUT("expense-budgets")
    suspend fun setBudget(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") storeId: String,
        @Body body: ExpenseBudgetSetBody,
    ): ExpenseBudgetReportDto

    @GET("reports/cash-flow")
    suspend fun cashFlow(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") storeId: String,
        @Query("from_date") fromDate: String? = null,
        @Query("to_date") toDate: String? = null,
        @Query("compare") compare: Boolean = true,
    ): CashFlowReportDto

    @GET("reports/consolidated/profit-loss")
    suspend fun consolidatedProfitLoss(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") storeId: String,
        @Query("from_date") fromDate: String? = null,
        @Query("to_date") toDate: String? = null,
    ): ConsolidatedProfitLossDto

    @GET("reports/consolidated/cash-flow")
    suspend fun consolidatedCashFlow(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") storeId: String,
        @Query("from_date") fromDate: String? = null,
        @Query("to_date") toDate: String? = null,
    ): ConsolidatedCashFlowDto

    @Multipart
    @POST("media/assets")
    suspend fun uploadReceipt(
        @Header("Authorization") bearer: String,
        @Part file: MultipartBody.Part,
    ): MediaAssetDto
}

object ExpensesHttp {
    val api: ExpensesApi by lazy {
        Retrofit.Builder()
            .baseUrl(ApiClient.BASE_URL)
            .client(ApiClient.http)
            .addConverterFactory(GsonConverterFactory.create())
            .build()
            .create(ExpensesApi::class.java)
    }
}

class ExpensesRepository(private val api: ExpensesApi = ExpensesHttp.api) {

    private fun bearer(): String =
        "Bearer " + (Session.token ?: throw IllegalStateException("Not signed in"))

    private fun store(): String =
        Session.storeId ?: throw IllegalStateException("No store selected for this account")

    suspend fun categories(includeArchived: Boolean = false): List<ExpenseCategoryDto> =
        api.categories(bearer(), includeArchived)

    suspend fun createCategory(name: String): ExpenseCategoryDto =
        api.createCategory(bearer(), ExpenseCategoryCreateBody(name.trim()))

    suspend fun renameCategory(id: String, name: String): ExpenseCategoryDto =
        api.updateCategory(bearer(), id, ExpenseCategoryUpdateBody(name = name.trim()))

    suspend fun archiveCategory(id: String) = api.deleteCategory(bearer(), id)

    suspend fun restoreCategory(id: String): ExpenseCategoryDto =
        api.updateCategory(bearer(), id, ExpenseCategoryUpdateBody(isActive = true))

    suspend fun list(
        period: ReportPeriod,
        status: String? = null,
        search: String? = null,
        limit: Int = 100,
        offset: Int = 0,
    ): ExpenseListDto = api.expenses(
        bearer(),
        store(),
        fromDate = period.from,
        toDate = period.to,
        status = status?.takeIf { it.isNotBlank() },
        search = search?.trim()?.takeIf { it.isNotBlank() },
        limit = limit,
        offset = offset,
    )

    suspend fun create(body: ExpenseCreateBody): ExpenseDto = api.createExpense(bearer(), store(), body)

    suspend fun update(id: String, body: ExpenseUpdateBody): ExpenseDto =
        api.updateExpense(bearer(), store(), id, body)

    suspend fun delete(id: String) = api.deleteExpense(bearer(), store(), id)

    suspend fun submit(id: String): ExpenseDto = api.submitExpense(bearer(), store(), id)

    suspend fun void(id: String): ExpenseDto = api.voidExpense(bearer(), store(), id)

    suspend fun profitLoss(period: ReportPeriod): ProfitLossDto =
        api.profitLoss(bearer(), store(), period.from, period.to, true)

    suspend fun budget(month: String): ExpenseBudgetReportDto =
        api.budget(bearer(), store(), month)

    suspend fun saveBudget(month: String, values: Map<String, String>): ExpenseBudgetReportDto =
        api.setBudget(
            bearer(),
            store(),
            ExpenseBudgetSetBody(
                month = month,
                items = values.map { (categoryId, amount) -> ExpenseBudgetItemBody(categoryId, amount.trim().ifBlank { "0" }) },
            ),
        )

    suspend fun cashFlow(period: ReportPeriod): CashFlowReportDto =
        api.cashFlow(bearer(), store(), period.from, period.to, true)

    suspend fun consolidatedProfitLoss(period: ReportPeriod): ConsolidatedProfitLossDto =
        api.consolidatedProfitLoss(bearer(), store(), period.from, period.to)

    suspend fun consolidatedCashFlow(period: ReportPeriod): ConsolidatedCashFlowDto =
        api.consolidatedCashFlow(bearer(), store(), period.from, period.to)

    suspend fun uploadReceipt(filename: String, mimeType: String, bytes: ByteArray): MediaAssetDto =
        api.uploadReceipt(bearer(), expenseReceiptPart(filename, mimeType, bytes))
}

/** Shared by the Expenses screen and the P&L card on Reports. */
class ExpensesViewModel(
    private val repository: ExpensesRepository = ExpensesRepository(),
) : ViewModel() {

    var state: LoadState<ExpenseListDto> by mutableStateOf(LoadState.Loading)
        private set

    var categories: List<ExpenseCategoryDto> by mutableStateOf(emptyList())
        private set

    /** The month's budget, only for the current-month view. Null when no plan exists. */
    var budget: ExpenseBudgetReportDto? by mutableStateOf(null)
        private set

    /** Operating costs belong to the current month by default, not to today. */
    var period: ReportPeriod by mutableStateOf(ReportPeriod.ThisMonth)
        private set

    var status: String? by mutableStateOf(null)
        private set

    var search: String by mutableStateOf("")
        private set

    var saving: Boolean by mutableStateOf(false)
        private set

    var saveError: String? by mutableStateOf(null)
        private set

    /** A failed submit/void/delete, shown once and cleared on the next action. */
    var actionError: String? by mutableStateOf(null)
        private set

    /** True while a receipt photo is being uploaded to the media library. */
    var uploadingReceipt: Boolean by mutableStateOf(false)
        private set

    /** A failed receipt upload, shown in the expense form. */
    var receiptError: String? by mutableStateOf(null)
        private set

    init { refresh() }

    fun select(next: ReportPeriod) {
        if (next != period) {
            period = next
            load()
        }
    }

    fun selectStatus(next: String?) {
        if (next != status) {
            status = next
            load()
        }
    }

    fun updateSearch(next: String) {
        search = next
    }

    fun clearErrors() {
        saveError = null
        actionError = null
        receiptError = null
    }

    fun refresh() {
        loadCategories()
        load()
    }

    private fun loadCategories() {
        viewModelScope.launch {
            try {
                categories = repository.categories()
            } catch (_: Exception) {
                // The seeded categories stay usable; the form shows whatever was loaded last.
            }
        }
    }

    fun load() {
        state = LoadState.Loading
        budget = null
        viewModelScope.launch {
            state = try {
                LoadState.Ready(repository.list(period, status, search))
            } catch (problem: Exception) {
                LoadState.Failed(readableMessage(problem) ?: "Could not load expenses")
            }
            budget = readBudget()
        }
    }

    private suspend fun readBudget(): ExpenseBudgetReportDto? =
        if (period == ReportPeriod.ThisMonth) {
            try {
                repository.budget(period.from.take(7))
            } catch (_: Exception) {
                null
            }
        } else {
            null
        }

    /** Saves the month's budget map (blank/zero clears) and replaces the shown report. */
    fun saveBudget(month: String, values: Map<String, String>, onSaved: () -> Unit) {
        if (saving) return
        saving = true
        saveError = null
        viewModelScope.launch {
            try {
                budget = repository.saveBudget(month, values)
                saving = false
                onSaved()
            } catch (problem: Exception) {
                saving = false
                saveError = readableMessage(problem) ?: "Could not save the budget"
            }
        }
    }

    /** Creates or updates an expense, then reloads so the list shows what the server stored. */
    fun save(
        editingId: String?,
        body: ExpenseCreateBody,
        onSaved: () -> Unit,
    ) {
        if (saving) return
        saving = true
        saveError = null
        viewModelScope.launch {
            try {
                if (editingId == null) {
                    repository.create(body)
                } else {
                    repository.update(
                        editingId,
                        ExpenseUpdateBody(
                            spentOn = body.spentOn,
                            amount = body.amount,
                            categoryId = body.categoryId,
                            taxAmount = body.taxAmount,
                            payee = body.payee.orEmpty(),
                            paymentMethod = body.paymentMethod,
                            reference = body.reference.orEmpty(),
                            note = body.note.orEmpty(),
                            receiptUrl = body.receiptUrl,
                            recurrence = body.recurrence,
                            recurrenceEndOn = body.recurrenceEndOn,
                            submit = body.submit,
                        ),
                    )
                }
                state = LoadState.Ready(repository.list(period, status, search))
                budget = readBudget()
                saving = false
                onSaved()
            } catch (problem: Exception) {
                saving = false
                saveError = readableMessage(problem) ?: "Could not save the expense"
            }
        }
    }

    /** Uploads a receipt photo and hands its stored URL back to the expense form. */
    fun uploadReceipt(filename: String, mimeType: String, bytes: ByteArray, onUploaded: (String) -> Unit) {
        if (uploadingReceipt) return
        uploadingReceipt = true
        receiptError = null
        viewModelScope.launch {
            try {
                val asset = repository.uploadReceipt(filename, mimeType, bytes)
                uploadingReceipt = false
                onUploaded(asset.url)
            } catch (problem: Exception) {
                uploadingReceipt = false
                receiptError = readableMessage(problem) ?: "Could not upload the receipt"
            }
        }
    }

    fun submit(id: String) = act("Could not post the expense") { repository.submit(id) }

    fun void(id: String) = act("Could not void the expense") { repository.void(id) }

    fun delete(id: String) = act("Could not delete the draft") { repository.delete(id) }

    private fun act(failure: String, work: suspend () -> Unit) {
        if (saving) return
        saving = true
        actionError = null
        viewModelScope.launch {
            try {
                work()
                state = LoadState.Ready(repository.list(period, status, search))
                budget = readBudget()
                saving = false
            } catch (problem: Exception) {
                saving = false
                actionError = readableMessage(problem) ?: failure
            }
        }
    }
}

/** Maps the server's statuses to a label and a shape the UI understands. */
enum class ExpenseStatus(val label: String) {
    Posted("Posted"),
    Pending("Waiting"),
    Draft("Draft"),
    Rejected("Rejected"),
    Void("Void");

    companion object {
        fun of(raw: String?): ExpenseStatus = when (raw?.lowercase()) {
            "posted" -> Posted
            "pending" -> Pending
            "draft" -> Draft
            "rejected" -> Rejected
            "void" -> Void
            else -> Draft
        }
    }
}

/** A category the form can offer. Archived categories stay out of new entries. */
fun List<ExpenseCategoryDto>.activeCategories(): List<ExpenseCategoryDto> =
    filter { it.isActive }.ifEmpty { this }
