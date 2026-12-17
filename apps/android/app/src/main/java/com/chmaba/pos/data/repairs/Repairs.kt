package com.chmaba.pos.data.repairs

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.chmaba.pos.data.catalog.CatalogRepository
import com.chmaba.pos.data.catalog.ProductDto
import com.chmaba.pos.data.orders.Session
import com.chmaba.pos.data.plans.ApiClient
import com.chmaba.pos.data.readableMessage
import com.chmaba.pos.data.store.LoadState
import com.chmaba.pos.data.store.OrderDto
import com.google.gson.annotations.SerializedName
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.Header
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query

/**
 * Repair orders: a paid repair job for a customer's device
 * (docs/repair-order-plan.md), mirroring the API's /repair-orders surface.
 *
 * The invoice is created by `collect` on the server (an ordinary sale at the
 * approved quote prices); this client only drives the job workflow.
 */

data class RepairOrderLineDto(
    @SerializedName("id") val id: String = "",
    @SerializedName("kind") val kind: String = "labour",
    @SerializedName("description") val description: String = "",
    @SerializedName("quantity") val quantity: String = "1",
    @SerializedName("unit_price") val unitPrice: String = "0.00",
    @SerializedName("line_total") val lineTotal: String = "0.00",
    @SerializedName("product_id") val productId: String? = null,
    @SerializedName("variant_id") val variantId: String? = null,
    @SerializedName("serial_number") val serialNumber: String? = null,
    @SerializedName("unit_cost") val unitCost: String? = null,
    @SerializedName("stock_consumed") val stockConsumed: Boolean = false,
)

data class RepairOrderEventDto(
    @SerializedName("id") val id: String = "",
    @SerializedName("from_status") val fromStatus: String? = null,
    @SerializedName("to_status") val toStatus: String = "",
    @SerializedName("note") val note: String? = null,
    @SerializedName("created_at") val createdAt: String? = null,
)

data class RepairOrderDto(
    @SerializedName("id") val id: String = "",
    @SerializedName("job_number") val jobNumber: String = "",
    @SerializedName("customer_id") val customerId: String? = null,
    @SerializedName("customer_name") val customerName: String? = null,
    @SerializedName("serial_number") val serialNumber: String? = null,
    @SerializedName("device_description") val deviceDescription: String = "",
    @SerializedName("accessories") val accessories: List<String> = emptyList(),
    @SerializedName("issue") val issue: String = "",
    @SerializedName("diagnosis") val diagnosis: String? = null,
    @SerializedName("status") val status: String = "intake",
    @SerializedName("shop_owned") val shopOwned: Boolean = false,
    @SerializedName("quote_total") val quoteTotal: String? = null,
    @SerializedName("promised_at") val promisedAt: String? = null,
    @SerializedName("order_id") val orderId: String? = null,
    @SerializedName("received_at") val receivedAt: String? = null,
    @SerializedName("completed_at") val completedAt: String? = null,
    @SerializedName("collected_at") val collectedAt: String? = null,
    @SerializedName("lines") val lines: List<RepairOrderLineDto> = emptyList(),
    @SerializedName("events") val events: List<RepairOrderEventDto> = emptyList(),
)

data class RepairOrderCreateBody(
    @SerializedName("device_description") val deviceDescription: String,
    @SerializedName("issue") val issue: String,
    @SerializedName("serial_number") val serialNumber: String? = null,
)

data class RepairOrderLineBody(
    @SerializedName("kind") val kind: String,
    @SerializedName("description") val description: String,
    @SerializedName("quantity") val quantity: String = "1",
    @SerializedName("unit_price") val unitPrice: String,
    @SerializedName("product_id") val productId: String? = null,
    @SerializedName("serial_number") val serialNumber: String? = null,
)

data class RepairOrderActionBody(
    @SerializedName("note") val note: String? = null,
)

data class RepairOrderCollectBody(
    @SerializedName("labour_product_id") val labourProductId: String? = null,
    @SerializedName("payment_method") val paymentMethod: String = "cash",
)

/** Human labels for the API status values, shared by the list and the drawer. */
fun repairStatusLabel(status: String): String = when (status) {
    "intake" -> "Intake"
    "quoted" -> "Quoted"
    "approved" -> "Approved"
    "in_progress" -> "In progress"
    "ready" -> "Ready"
    "collected" -> "Collected"
    "returned_to_stock" -> "Back in stock"
    "warranty" -> "Warranty"
    "declined" -> "Declined"
    "cancelled" -> "Cancelled"
    else -> status.replaceFirstChar { it.uppercase() }
}

fun canEditRepairLines(status: String): Boolean = status == "intake" || status == "quoted"

fun canCancelRepair(status: String): Boolean =
    status == "intake" || status == "quoted" || status == "approved" || status == "in_progress" || status == "ready"

interface RepairsApi {
    @GET("repair-orders")
    suspend fun list(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") store: String,
        @Query("limit") limit: Int = 200,
    ): List<RepairOrderDto>

    @GET("repair-orders/{id}")
    suspend fun get(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") store: String,
        @Path("id") id: String,
    ): RepairOrderDto

    @POST("repair-orders")
    suspend fun create(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") store: String,
        @Body body: RepairOrderCreateBody,
    ): RepairOrderDto

    @POST("repair-orders/{id}/lines")
    suspend fun addLine(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") store: String,
        @Path("id") id: String,
        @Body body: RepairOrderLineBody,
    ): RepairOrderDto

    @DELETE("repair-orders/{id}/lines/{lineId}")
    suspend fun removeLine(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") store: String,
        @Path("id") id: String,
        @Path("lineId") lineId: String,
    ): RepairOrderDto

    @POST("repair-orders/{id}/{action}")
    suspend fun action(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") store: String,
        @Path("id") id: String,
        @Path("action") action: String,
        @Body body: RepairOrderActionBody = RepairOrderActionBody(),
    ): RepairOrderDto

    @POST("repair-orders/{id}/collect")
    suspend fun collect(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") store: String,
        @Path("id") id: String,
        @Body body: RepairOrderCollectBody,
    ): RepairOrderDto

    /** The linked sale; reading it lets the API reconcile a pending KHQR and exposes its QR string. */
    @GET("orders/{id}")
    suspend fun order(
        @Header("Authorization") bearer: String,
        @Header("X-Store-ID") store: String,
        @Path("id") id: String,
    ): OrderDto
}

object RepairsHttp {
    val api: RepairsApi by lazy {
        Retrofit.Builder()
            .baseUrl(ApiClient.BASE_URL)
            .client(ApiClient.http)
            .addConverterFactory(GsonConverterFactory.create())
            .build()
            .create(RepairsApi::class.java)
    }
}

class RepairsRepository(
    private val api: RepairsApi = RepairsHttp.api,
    private val catalog: CatalogRepository = CatalogRepository(),
) {
    private fun bearer(): String =
        "Bearer " + (Session.token ?: throw IllegalStateException("Not signed in"))

    private fun store(): String =
        Session.storeId ?: throw IllegalStateException("No store selected for this account")

    suspend fun list(): List<RepairOrderDto> = api.list(bearer(), store())

    suspend fun get(id: String): RepairOrderDto = api.get(bearer(), store(), id)

    suspend fun create(device: String, issue: String, serialNumber: String?): RepairOrderDto =
        api.create(bearer(), store(), RepairOrderCreateBody(device, issue, serialNumber?.trim()?.takeIf { it.isNotEmpty() }))

    suspend fun addLine(id: String, body: RepairOrderLineBody): RepairOrderDto =
        api.addLine(bearer(), store(), id, body)

    suspend fun removeLine(id: String, lineId: String): RepairOrderDto =
        api.removeLine(bearer(), store(), id, lineId)

    suspend fun action(id: String, action: String): RepairOrderDto =
        api.action(bearer(), store(), id, action, RepairOrderActionBody())

    suspend fun collect(id: String, labourProductId: String?, paymentMethod: String): RepairOrderDto =
        api.collect(bearer(), store(), id, RepairOrderCollectBody(labourProductId, paymentMethod))

    suspend fun order(id: String): OrderDto = api.order(bearer(), store(), id)

    suspend fun products(): List<ProductDto> = catalog.products()
}

class RepairsViewModel(
    private val repository: RepairsRepository = RepairsRepository(),
) : ViewModel() {

    var state: LoadState<List<RepairOrderDto>> by mutableStateOf(LoadState.Loading)
        private set

    var products: List<ProductDto> by mutableStateOf(emptyList())
        private set

    var selected: RepairOrderDto? by mutableStateOf(null)
        private set

    var busy: Boolean by mutableStateOf(false)
        private set

    var actionError: String? by mutableStateOf(null)
        private set

    /** The pending KHQR invoice linked to a ready customer repair while it waits to settle. */
    var pendingOrderId: String? by mutableStateOf(null)
        private set

    var pendingInvoice: OrderDto? by mutableStateOf(null)
        private set

    private var pendingPoll: Job? = null

    init { refresh() }

    private fun select(job: RepairOrderDto?) {
        selected = job
        pendingPoll?.cancel()
        pendingPoll = null
        if (job != null && job.status == "ready" && !job.shopOwned && !job.orderId.isNullOrBlank()) {
            val orderId = job.orderId
            pendingOrderId = orderId
            pendingInvoice = null
            pendingPoll = viewModelScope.launch {
                while (isActive) {
                    try {
                        val invoice = repository.order(orderId)
                        if (invoice.status == "paid") {
                            val fresh = repository.get(job.id)
                            val current = (state as? LoadState.Ready)?.data.orEmpty()
                            state = LoadState.Ready(current.map { if (it.id == fresh.id) fresh else it })
                            selected = fresh
                            pendingOrderId = null
                            pendingInvoice = null
                            break
                        }
                        if (invoice.status != "payment_pending") {
                            // Cancelled, expired or failed: the job can be collected another way.
                            pendingOrderId = null
                            pendingInvoice = null
                            break
                        }
                        pendingInvoice = invoice
                    } catch (_: Exception) {
                        // A transient read failure keeps the panel on its last known QR.
                    }
                    delay(4000)
                }
            }
        } else {
            pendingOrderId = null
            pendingInvoice = null
        }
    }

    fun refresh() {
        state = LoadState.Loading
        viewModelScope.launch {
            state = try {
                LoadState.Ready(repository.list())
            } catch (problem: Exception) {
                LoadState.Failed(readableMessage(problem) ?: "Could not load repair orders")
            }
            try {
                products = repository.products()
            } catch (_: Exception) {
                // The part picker simply stays empty.
            }
        }
    }

    fun open(id: String) {
        viewModelScope.launch {
            try {
                select(repository.get(id))
                actionError = null
            } catch (problem: Exception) {
                actionError = readableMessage(problem) ?: "Could not open the repair order"
            }
        }
    }

    fun close() {
        select(null)
        actionError = null
    }

    fun clearError() {
        actionError = null
    }

    fun create(device: String, issue: String, serialNumber: String?, onCreated: () -> Unit = {}) {
        if (device.isBlank() || issue.isBlank()) {
            actionError = "Enter the device and the reported issue"
            return
        }
        busy = true
        actionError = null
        viewModelScope.launch {
            try {
                val created = repository.create(device.trim(), issue.trim(), serialNumber)
                select(created)
                val current = (state as? LoadState.Ready)?.data.orEmpty()
                state = LoadState.Ready(listOf(created) + current)
                onCreated()
            } catch (problem: Exception) {
                actionError = readableMessage(problem) ?: "Could not open the repair order"
            } finally {
                busy = false
            }
        }
    }

    fun addLine(
        jobId: String,
        kind: String,
        description: String,
        quantity: String,
        unitPrice: String,
        productId: String?,
        serialNumber: String? = null,
        onAdded: () -> Unit = {},
    ) {
        if (description.isBlank() || unitPrice.isBlank()) {
            actionError = "Enter a description and a price"
            return
        }
        if (kind == "part" && productId.isNullOrBlank()) {
            actionError = "Choose the part product"
            return
        }
        val serialisedPart = kind == "part" && products.firstOrNull { it.id == productId }?.trackSerials == true
        if (serialisedPart && serialNumber.isNullOrBlank()) {
            actionError = "Enter the serial number of the part unit"
            return
        }
        perform({
            repository.addLine(
                jobId,
                RepairOrderLineBody(
                    kind = kind,
                    description = description.trim(),
                    quantity = if (serialisedPart) "1" else quantity.takeIf { it.isNotBlank() } ?: "1",
                    unitPrice = unitPrice.trim(),
                    productId = productId?.takeIf { it.isNotBlank() },
                    serialNumber = if (serialisedPart) serialNumber?.trim() else null,
                ),
            )
        }, "Could not add the line", onAdded)
    }

    fun removeLine(jobId: String, lineId: String) {
        perform({ repository.removeLine(jobId, lineId) }, "Could not remove the line")
    }

    fun action(jobId: String, action: String) {
        busy = true
        actionError = null
        viewModelScope.launch {
            try {
                val next = repository.action(jobId, action)
                if (next.status == "pending_approval") {
                    // A high-value quote above the approval threshold waits for a
                    // manager; the job stays quoted in the list until decided.
                    select(repository.get(jobId))
                    actionError = "Sent for manager approval"
                } else {
                    select(next)
                    val current = (state as? LoadState.Ready)?.data.orEmpty()
                    state = LoadState.Ready(current.map { if (it.id == next.id) next else it })
                }
            } catch (problem: Exception) {
                actionError = readableMessage(problem) ?: "Could not update the repair order"
            } finally {
                busy = false
            }
        }
    }

    fun collect(jobId: String, labourProductId: String?, paymentMethod: String, onDone: () -> Unit = {}) {
        perform({ repository.collect(jobId, labourProductId, paymentMethod) }, "Could not collect the repair", onDone)
    }

    private fun perform(block: suspend () -> RepairOrderDto, failure: String, onDone: () -> Unit = {}) {
        busy = true
        actionError = null
        viewModelScope.launch {
            try {
                val next = block()
                select(next)
                val current = (state as? LoadState.Ready)?.data.orEmpty()
                state = LoadState.Ready(current.map { if (it.id == next.id) next else it })
                onDone()
            } catch (problem: Exception) {
                actionError = readableMessage(problem) ?: failure
            } finally {
                busy = false
            }
        }
    }
}
