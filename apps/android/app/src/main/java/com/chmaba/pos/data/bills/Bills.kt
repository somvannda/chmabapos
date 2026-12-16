package com.chmaba.pos.data.bills

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.chmaba.pos.data.expenses.ExpenseCategoryDto
import com.chmaba.pos.data.orders.Session
import com.chmaba.pos.data.plans.ApiClient
import com.chmaba.pos.data.readableMessage
import com.chmaba.pos.data.store.LoadState
import com.google.gson.annotations.SerializedName
import kotlinx.coroutines.launch
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.Header
import retrofit2.http.PATCH
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query

/**
 * Vendor bills: a payable tracked by due date. Paying one records the cost in the
 * expense ledger, dated on the bill's issue date so it replaces the accrued line
 * in profit and loss; cash flow sees the payment on the payment day.
 */

data class SupplierBillDto(
    @SerializedName("id") val id: String = "",
    @SerializedName("store_id") val storeId: String = "",
    @SerializedName("store_name") val storeName: String? = null,
    @SerializedName("supplier_id") val supplierId: String? = null,
    @SerializedName("vendor_name") val vendorName: String = "",
    @SerializedName("category_id") val categoryId: String = "",
    @SerializedName("category_name") val categoryName: String = "",
    @SerializedName("invoice_number") val invoiceNumber: String = "",
    @SerializedName("issued_on") val issuedOn: String = "",
    @SerializedName("due_on") val dueOn: String = "",
    @SerializedName("amount") val amount: String = "0.00",
    @SerializedName("tax_amount") val taxAmount: String = "0.00",
    @SerializedName("currency_code") val currencyCode: String = "USD",
    @SerializedName("status") val status: String = "open",
    @SerializedName("paid_on") val paidOn: String? = null,
    @SerializedName("payment_method") val paymentMethod: String? = null,
    @SerializedName("expense_id") val expenseId: String? = null,
    @SerializedName("notes") val notes: String? = null,
    @SerializedName("days_overdue") val daysOverdue: Int = 0,
    @SerializedName("is_overdue") val isOverdue: Boolean = false,
    @SerializedName("created_at") val createdAt: String? = null,
)

data class SupplierBillCreateBody(
    @SerializedName("vendor_name") val vendorName: String,
    @SerializedName("category_id") val categoryId: String,
    @SerializedName("invoice_number") val invoiceNumber: String,
    @SerializedName("issued_on") val issuedOn: String,
    @SerializedName("due_on") val dueOn: String,
    @SerializedName("amount") val amount: String,
    @SerializedName("tax_amount") val taxAmount: String = "0",
    @SerializedName("notes") val notes: String? = null,
)

data class SupplierBillUpdateBody(
    @SerializedName("vendor_name") val vendorName: String,
    @SerializedName("category_id") val categoryId: String,
    @SerializedName("invoice_number") val invoiceNumber: String,
    @SerializedName("issued_on") val issuedOn: String,
    @SerializedName("due_on") val dueOn: String,
    @SerializedName("amount") val amount: String,
    @SerializedName("tax_amount") val taxAmount: String,
    @SerializedName("notes") val notes: String,
)

data class SupplierBillPayBody(
    @SerializedName("paid_on") val paidOn: String,
    @SerializedName("payment_method") val paymentMethod: String = "cash",
    @SerializedName("reference") val reference: String? = null,
)

data class BillAgingBucketDto(
    @SerializedName("label") val label: String = "",
    @SerializedName("amount") val amount: String = "0.00",
    @SerializedName("count") val count: Int = 0,
)

data class BillVendorDto(
    @SerializedName("vendor_name") val vendorName: String = "",
    @SerializedName("open_total") val openTotal: String = "0.00",
    @SerializedName("overdue_total") val overdueTotal: String = "0.00",
    @SerializedName("count") val count: Int = 0,
)

data class BillsDueReportDto(
    @SerializedName("as_of_date") val asOfDate: String = "",
    @SerializedName("horizon_days") val horizonDays: Int = 30,
    @SerializedName("currency_code") val currencyCode: String = "USD",
    @SerializedName("total_open") val totalOpen: String = "0.00",
    @SerializedName("open_count") val openCount: Int = 0,
    @SerializedName("total_overdue") val totalOverdue: String = "0.00",
    @SerializedName("overdue_count") val overdueCount: Int = 0,
    @SerializedName("total_due_soon") val totalDueSoon: String = "0.00",
    @SerializedName("due_soon_count") val dueSoonCount: Int = 0,
    @SerializedName("aging") val aging: List<BillAgingBucketDto> = emptyList(),
    @SerializedName("by_vendor") val byVendor: List<BillVendorDto> = emptyList(),
    @SerializedName("bills") val bills: List<SupplierBillDto> = emptyList(),
)

interface BillsApi {
    @GET("supplier-bills")
    suspend fun bills(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") storeId: String,
        @Query("status") status: String? = null,
        @Query("search") search: String? = null,
    ): List<SupplierBillDto>

    @POST("supplier-bills")
    suspend fun createBill(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") storeId: String,
        @Body body: SupplierBillCreateBody,
    ): SupplierBillDto

    @PATCH("supplier-bills/{id}")
    suspend fun updateBill(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") storeId: String,
        @Path("id") id: String,
        @Body body: SupplierBillUpdateBody,
    ): SupplierBillDto

    @POST("supplier-bills/{id}/pay")
    suspend fun payBill(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") storeId: String,
        @Path("id") id: String,
        @Body body: SupplierBillPayBody,
    ): SupplierBillDto

    @POST("supplier-bills/{id}/void")
    suspend fun voidBill(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") storeId: String,
        @Path("id") id: String,
    ): SupplierBillDto

    @GET("reports/bills-due")
    suspend fun billsDue(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") storeId: String,
    ): BillsDueReportDto

    @GET("expense-categories")
    suspend fun categories(@Header("Authorization") bearer: String): List<ExpenseCategoryDto>
}

object BillsHttp {
    val api: BillsApi by lazy {
        Retrofit.Builder()
            .baseUrl(ApiClient.BASE_URL)
            .client(ApiClient.http)
            .addConverterFactory(GsonConverterFactory.create())
            .build()
            .create(BillsApi::class.java)
    }
}

class BillsRepository(private val api: BillsApi = BillsHttp.api) {

    private fun bearer(): String =
        "Bearer " + (Session.token ?: throw IllegalStateException("Not signed in"))

    private fun store(): String =
        Session.storeId ?: throw IllegalStateException("No store selected for this account")

    suspend fun bills(status: String? = null, search: String? = null): List<SupplierBillDto> =
        api.bills(bearer(), store(), status?.takeIf { it.isNotBlank() }, search?.trim()?.takeIf { it.isNotBlank() })

    suspend fun create(body: SupplierBillCreateBody): SupplierBillDto = api.createBill(bearer(), store(), body)

    suspend fun update(id: String, body: SupplierBillUpdateBody): SupplierBillDto =
        api.updateBill(bearer(), store(), id, body)

    suspend fun pay(id: String, body: SupplierBillPayBody): SupplierBillDto =
        api.payBill(bearer(), store(), id, body)

    suspend fun void(id: String): SupplierBillDto = api.voidBill(bearer(), store(), id)

    suspend fun dueReport(): BillsDueReportDto = api.billsDue(bearer(), store())

    suspend fun categories(): List<ExpenseCategoryDto> = api.categories(bearer()).filter { it.isActive }
}

class BillsViewModel(
    private val repository: BillsRepository = BillsRepository(),
) : ViewModel() {

    var state: LoadState<List<SupplierBillDto>> by mutableStateOf(LoadState.Loading)
        private set

    var report: BillsDueReportDto? by mutableStateOf(null)
        private set

    var categories: List<ExpenseCategoryDto> by mutableStateOf(emptyList())
        private set

    /** "open" (default), "overdue", "all", "paid" or "void". */
    var tab: String by mutableStateOf("open")
        private set

    var search: String by mutableStateOf("")
        private set

    var saving: Boolean by mutableStateOf(false)
        private set

    var saveError: String? by mutableStateOf(null)
        private set

    var actionError: String? by mutableStateOf(null)
        private set

    init { refresh() }

    fun updateSearch(next: String) {
        search = next
    }

    fun selectTab(next: String) {
        if (next != tab) {
            tab = next
            load()
        }
    }

    fun clearErrors() {
        saveError = null
        actionError = null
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
                // Vendor name can still be typed without the category list.
            }
        }
    }

    fun load() {
        state = LoadState.Loading
        actionError = null
        viewModelScope.launch {
            state = try {
                val statusParam = when (tab) {
                    "open", "overdue" -> "open"
                    "paid" -> "paid"
                    "void" -> "void"
                    else -> null
                }
                var rows = repository.bills(statusParam, search)
                if (tab == "overdue") rows = rows.filter { it.isOverdue }
                report = try { repository.dueReport() } catch (_: Exception) { report }
                LoadState.Ready(rows)
            } catch (problem: Exception) {
                LoadState.Failed(readableMessage(problem) ?: "Could not load bills")
            }
        }
    }

    fun save(editingId: String?, body: SupplierBillCreateBody, onSaved: () -> Unit) {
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
                        SupplierBillUpdateBody(
                            vendorName = body.vendorName,
                            categoryId = body.categoryId,
                            invoiceNumber = body.invoiceNumber,
                            issuedOn = body.issuedOn,
                            dueOn = body.dueOn,
                            amount = body.amount,
                            taxAmount = body.taxAmount,
                            notes = body.notes.orEmpty(),
                        ),
                    )
                }
                saving = false
                onSaved()
                load()
            } catch (problem: Exception) {
                saving = false
                saveError = readableMessage(problem) ?: "Could not save the bill"
            }
        }
    }

    fun pay(id: String, body: SupplierBillPayBody, onPaid: () -> Unit) {
        if (saving) return
        saving = true
        actionError = null
        viewModelScope.launch {
            try {
                repository.pay(id, body)
                saving = false
                onPaid()
                load()
            } catch (problem: Exception) {
                saving = false
                actionError = readableMessage(problem) ?: "Could not pay the bill"
            }
        }
    }

    fun void(id: String) {
        if (saving) return
        saving = true
        actionError = null
        viewModelScope.launch {
            try {
                repository.void(id)
                saving = false
                load()
            } catch (problem: Exception) {
                saving = false
                actionError = readableMessage(problem) ?: "Could not void the bill"
            }
        }
    }
}

/** A bill's display state, derived from the status and the server's overdue flag. */
enum class BillState(val label: String) {
    Open("Open"),
    Overdue("Overdue"),
    Paid("Paid"),
    Void("Void");

    companion object {
        fun of(bill: SupplierBillDto): BillState = when (bill.status.lowercase()) {
            "paid" -> Paid
            "void" -> Void
            else -> if (bill.isOverdue) Overdue else Open
        }
    }
}
