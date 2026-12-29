package com.chmaba.pos.ui.screens.purchasing

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.chmaba.pos.ui.components.BadgeTone
import com.chmaba.pos.ui.components.ButtonSize
import com.chmaba.pos.ui.components.ButtonVariant
import com.chmaba.pos.ui.components.ChmabaBadge
import com.chmaba.pos.ui.components.ChmabaButton
import com.chmaba.pos.ui.icons.ChmabaIcons
import com.chmaba.pos.ui.theme.ChmabaBlue
import com.chmaba.pos.ui.theme.ChmabaGray400
import com.chmaba.pos.ui.theme.ChmabaGray500
import com.chmaba.pos.ui.theme.ChmabaGray900
import com.chmaba.pos.ui.theme.ChmabaLavender
import com.chmaba.pos.ui.theme.ChmabaSurface

private val PurchasingBg = Color(0xFFF7F7FA)
private val RowDivider = Color(0xFFF2F2F5)
private val YellowSoft = Color(0xFFFFF6DF)

/** Purchase-order lifecycle, matching the web's PO states. */
enum class PurchaseStatus(val label: String, val tone: BadgeTone) {
    Open("Open", BadgeTone.Blue),
    Partial("Partial", BadgeTone.Yellow),
    Received("Received", BadgeTone.Green),
    Cancelled("Cancelled", BadgeTone.Neutral),
    Draft("Draft", BadgeTone.Neutral),
}

/**
 * Maps the status strings the API actually writes to the screen's states.
 *
 * `receive_purchase` marks a half-arrived order `partially_received`; the old mapping only knew
 * `partial`, so it fell through to Draft and hid the order from the Partial filter.
 */
fun purchaseStatusOf(status: String?): PurchaseStatus = when (status?.lowercase()) {
    "ordered", "open" -> PurchaseStatus.Open
    "partial", "partially_received" -> PurchaseStatus.Partial
    "received" -> PurchaseStatus.Received
    "cancelled" -> PurchaseStatus.Cancelled
    "draft" -> PurchaseStatus.Draft
    else -> PurchaseStatus.Draft
}

/** A purchase order. The list payload carries its line snapshots, so the detail needs no request. */
data class PurchaseOrder(
    /** The API's id, for receiving it; [reference] is the number a person reads. */
    val id: String,
    val reference: String,
    val supplier: String,
    val supplierId: String? = null,
    val lineCount: Int,
    val date: String,
    val status: PurchaseStatus,
    val total: String,
    /** What the order asks for, as it was stored when it was raised. */
    val lines: List<PurchaseLine> = emptyList(),
    val note: String? = null,
)

/**
 * One line of an order.
 *
 * [quantity] is what was ordered, not what arrived; [receivedQuantity] is what did, and is what
 * makes the line's cost correctable. [productId] and [variantId] identify the line to the API.
 */
data class PurchaseLine(
    val name: String,
    val variant: String?,
    val sku: String,
    val quantity: Double,
    val unitCost: String?,
    /** Optional selling-price override frozen onto the stock received from this line. */
    val sellingPrice: String? = null,
    val productId: String = "",
    val variantId: String? = null,
    val receivedQuantity: Double = 0.0,
)

/** How one line is addressed by the cost correction: product plus variant, or just the product. */
fun purchaseLineKey(productId: String, variantId: String?): String = productId + "|" + (variantId ?: "")

fun purchaseLineKey(line: PurchaseLine): String = purchaseLineKey(line.productId, line.variantId)

/**
 * Whether the sheet should offer a cost correction for [line].
 *
 * Only a line with received units carries a cost to restate; the API refuses an unreceived one
 * with 409, and an order line without a product id cannot be addressed at all.
 */
fun canCorrectLineCost(line: PurchaseLine): Boolean =
    line.receivedQuantity > 0 && line.productId.isNotBlank()

/**
 * Why a corrected unit cost cannot be sent, or null when it can.
 *
 * Unlike the order form, a correction is never "no cost": it restates a figure the stock already
 * carries, so an empty field is refused rather than accepted.
 */
fun correctedUnitCostProblem(value: String): String? =
    if (value.trim().isEmpty()) "Enter the corrected unit cost." else unitCostProblem(value)

/** A suggested reorder derived from low stock, not stored data. */
data class ReorderSuggestion(
    val productName: String,
    val onHand: Int,
    val suggestedQuantity: Int,
)

/** Status filters. The prototype showed a chip strip per status; "All" is added
 *  so the default view isn't empty when no order is Open. */
private enum class PoFilter(val label: String, val status: PurchaseStatus?) {
    All("All", null),
    Open("Open", PurchaseStatus.Open),
    Partial("Partial", PurchaseStatus.Partial),
    Received("Received", PurchaseStatus.Received),
    Draft("Draft", PurchaseStatus.Draft),
}

/**
 * "1 line" or "2 lines" - the row said "1 lines" for every single-line order, which is every order
 * raised by the form this app now has. Kept as a named rule so it can be held to a test.
 */
fun lineWording(count: Int): String = count.toString() + (if (count == 1) " line" else " lines")

/**
 * One line of the purchase order being built.
 *
 * `PurchaseCreateBody.items` has always taken a list and the form could only ever send one, so a
 * delivery of five things became five orders. [name] is carried for the sheet's own list: the wire
 * body only needs the id.
 */
data class PoLine(
    val productId: String,
    val name: String,
    val quantity: Int,
    val unitCost: String? = null,
    val sellingPrice: String? = null,
    val variantId: String? = null,
    val receivedQuantity: Double = 0.0,
)

/**
 * The body a purchase order is raised with.
 *
 * This lives beside [PoLine], apart from the view model, so a test can hold it to the API's contract
 * without a screen, a device or a network. It is the same treatment the sale body has
 * (`SaleBodyContractTest`), and it exists for a sharper reason: `POST /purchases` reads a plain dict
 * and validates it by hand, so there is no schema to drift against - a field this app renames or
 * stops sending is a 404 or a 422 at the server and nothing at all in the `android` job.
 *
 * The golden file (app/src/test/resources/android-purchase-body.json) is this function's own output
 * for a fixed order, and the API's own suite posts that file to the real endpoint.
 */
fun purchaseBody(
    lines: List<PoLine>,
    supplierId: String?,
    note: String? = null,
): com.chmaba.pos.data.store.PurchaseCreateBody =
    com.chmaba.pos.data.store.PurchaseCreateBody(
        items = lines.map {
            com.chmaba.pos.data.store.PurchaseItemBody(
                productId = it.productId,
                variantId = it.variantId,
                quantity = it.quantity,
                // The API stores these with the line and reads them back when the order is
                // received. A blank value sends none: Gson writes no nulls, and a missing
                // selling_price means the variant/product catalog price applies.
                unitCost = it.unitCost,
                sellingPrice = it.sellingPrice,
            )
        },
        supplierId = supplierId,
        note = note,
    )

/** Whether an order can still be edited: until it is fully received, cancelled or deleted. */
fun canEditOrder(order: PurchaseOrder): Boolean =
    order.status == PurchaseStatus.Open || order.status == PurchaseStatus.Partial

/** One editable line on the order form, kept as text while a person types. */
data class PoEditLine(
    val key: String,
    val productId: String,
    val variantId: String?,
    val name: String,
    val variant: String?,
    val quantity: String,
    val unitCost: String,
    val sellingPrice: String = "",
    val receivedQuantity: Double,
)

/** Why the editable order lines cannot be sent, or null when they can. */
fun editLinesProblem(lines: List<PoEditLine>): String? {
    if (lines.isEmpty()) return "An order needs at least one line."
    for (line in lines) {
        val quantity = line.quantity.trim().toIntOrNull()
        if (quantity == null || quantity <= 0) return "Enter a whole quantity for ${line.name}."
        if (quantity < line.receivedQuantity) {
            return "${line.name} cannot be less than the ${line.receivedQuantity.toInt()} already received."
        }
        unitCostProblem(line.unitCost)?.let { return it }
        unitCostProblem(line.sellingPrice)?.let { return "Selling price: $it" }
    }
    return null
}

/** Converts the editable lines back to the wire shape; call only after [editLinesProblem] is null. */
fun editLinesToPoLines(lines: List<PoEditLine>): List<PoLine> =
    lines.map {
        PoLine(
            productId = it.productId,
            name = it.name,
            quantity = it.quantity.trim().toInt(),
            unitCost = it.unitCost.trim().ifBlank { null },
            sellingPrice = it.sellingPrice.trim().ifBlank { null },
            variantId = it.variantId,
            receivedQuantity = it.receivedQuantity,
        )
    }

/**
 * Why this unit cost cannot be used, or null when it can.
 *
 * Empty is a real answer - the API takes no cost at all - so it is allowed, and the form says
 * "optional". Anything else has to be a number, because a purchase line's cost becomes the cost
 * basis of the stock it receives: a typo here surfaces later as a wrong margin rather than as an
 * error, which is the worst way for it to surface.
 */
fun unitCostProblem(value: String): String? {
    val trimmed = value.trim()
    if (trimmed.isEmpty()) return null
    val number = trimmed.toDoubleOrNull() ?: return "The unit cost has to be a number, or left empty."
    if (number < 0) return "A unit cost cannot be negative."
    if (trimmed.substringAfter('.', "").length > 2) return "Use at most two decimal places."
    return null
}

/**
 * A serialized unit is sold at its own receipt cost, so an empty cost leaves the whole unit on
 * weighted average. Keep the field required for serial-tracked products only: non-serial stock can
 * still fall back to the store's costing method.
 */
fun serializedUnitCostProblem(trackSerials: Boolean, value: String): String? =
    if (trackSerials && value.trim().isEmpty()) {
        "Serialized stock needs a unit cost so each received unit has a cost basis."
    } else {
        null
    }

/**
 * The lines after adding one: the same product again adds to the quantity it already has rather
 * than appearing twice, which is what a person reading the list expects.
 *
 * Pure, so a test can hold it.
 */
fun withLine(lines: List<PoLine>, line: PoLine): List<PoLine> {
    val existing = lines.indexOfFirst { it.productId == line.productId }
    if (existing < 0) return lines + line
    val merged = lines[existing]
    return lines.toMutableList().also {
        // The quantities add up. The cost is what the new line states, or what the line already
        // had when the new one says nothing, so adding a line without a cost does not erase one.
        it[existing] = merged.copy(
            quantity = merged.quantity + line.quantity,
            unitCost = line.unitCost ?: merged.unitCost,
            sellingPrice = line.sellingPrice ?: merged.sellingPrice,
        )
    }
}

/** And without one, for the sheet's remove. */
fun withoutLine(lines: List<PoLine>, productId: String): List<PoLine> =
    lines.filterNot { it.productId == productId }

/**
 * What the order asks for and what actually arrived, read from the snapshots the list already
 * returned.
 *
 * The API has no `GET /purchases/{id}`, and it does not need one for this: `GET /purchases` carries
 * each order's stored lines, including what was received. A received line's cost is the basis the
 * margin report puts on a sale, so it can be restated here - the same correction the web app
 * offers on its purchase-order detail.
 */
@Composable
private fun PurchaseOrderSheet(
    order: PurchaseOrder,
    costingKey: String?,
    costError: String?,
    onClearCostError: () -> Unit,
    onCorrectCost: (PurchaseLine, String, () -> Unit) -> Unit,
    onEdit: () -> Unit,
    onDismiss: () -> Unit,
) {
    var editingKey by remember { mutableStateOf<String?>(null) }
    var costDraft by remember { mutableStateOf("") }
    androidx.compose.material3.AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = ChmabaSurface,
        title = {
            Text(order.reference, color = ChmabaGray900, fontSize = 16.sp, fontWeight = FontWeight.ExtraBold)
        },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                Text(order.supplier + " · " + order.date, color = ChmabaGray500, fontSize = 11.5.sp)
                Spacer(Modifier.height(10.dp))
                order.lines.forEachIndexed { index, line ->
                    if (index > 0) Spacer(Modifier.height(8.dp))
                    Text(
                        line.name + (line.variant?.let { " · " + it } ?: ""),
                        color = ChmabaGray900,
                        fontSize = 12.sp,
                        fontWeight = FontWeight.Bold,
                    )
                    Text(
                        orderedLabel(line) ,
                        color = ChmabaGray400,
                        fontSize = 10.sp,
                    )
                    if (canCorrectLineCost(line)) {
                        val key = purchaseLineKey(line)
                        if (editingKey == key) {
                            val problem = correctedUnitCostProblem(costDraft)
                            Spacer(Modifier.height(4.dp))
                            com.chmaba.pos.ui.components.ChmabaTextField(
                                value = costDraft,
                                onValueChange = { costDraft = it; onClearCostError() },
                                label = "Corrected unit cost",
                            )
                            if (problem != null) {
                                Spacer(Modifier.height(4.dp))
                                Text(problem, color = ChmabaGray900, fontSize = 10.5.sp, lineHeight = 15.sp)
                            }
                            Spacer(Modifier.height(4.dp))
                            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                ChmabaButton(
                                    onClick = { onCorrectCost(line, costDraft.trim()) { editingKey = null } },
                                    text = if (costingKey == key) "Saving…" else "Save cost",
                                    variant = ButtonVariant.Primary,
                                    size = ButtonSize.Small,
                                    enabled = problem == null && costingKey == null,
                                )
                                ChmabaButton(
                                    onClick = { editingKey = null; onClearCostError() },
                                    text = "Cancel",
                                    variant = ButtonVariant.Outline,
                                    size = ButtonSize.Small,
                                    enabled = costingKey == null,
                                )
                            }
                        } else {
                            Spacer(Modifier.height(4.dp))
                            ChmabaButton(
                                onClick = {
                                    editingKey = key
                                    costDraft = line.unitCost ?: ""
                                    onClearCostError()
                                },
                                text = if (line.unitCost != null) "Correct cost · ${line.unitCost}" else "Set cost",
                                variant = ButtonVariant.Outline,
                                size = ButtonSize.Small,
                                enabled = costingKey == null,
                            )
                        }
                    }
                }
                costError?.let { problem ->
                    Spacer(Modifier.height(10.dp))
                    Text(problem, color = ChmabaGray900, fontSize = 11.sp, lineHeight = 16.sp)
                }
                order.note?.takeIf { it.isNotBlank() }?.let {
                    Spacer(Modifier.height(10.dp))
                    Text(it, color = ChmabaGray500, fontSize = 10.5.sp, lineHeight = 15.sp)
                }
                if (canEditOrder(order)) {
                    Spacer(Modifier.height(12.dp))
                    ChmabaButton(
                        onClick = onEdit,
                        text = "Edit order",
                        variant = ButtonVariant.Outline,
                        size = ButtonSize.Small,
                        modifier = Modifier.fillMaxWidth(),
                        enabled = costingKey == null,
                    )
                    Text(
                        "Change the supplier, note or lines before receiving. Received units keep their quantity and cost basis.",
                        color = ChmabaGray400,
                        fontSize = 9.5.sp,
                        lineHeight = 13.sp,
                    )
                }
            }
        },
        confirmButton = {
            ChmabaButton(
                onClick = onDismiss,
                text = "Close",
                variant = ButtonVariant.Outline,
                size = ButtonSize.Small,
            )
        },
    )
}

private fun quantityText(value: Double): String =
    if (value == value.toLong().toDouble()) {
        value.toLong().toString()
    } else {
        String.format(java.util.Locale.US, "%.3f", value)
    }

/**
 * "3 ordered · 2 received · 1.20 each · COF-001", omitting what the order did not record.
 *
 * What arrived is included once the line has been received, because a line with received units is
 * the one whose cost can be corrected from this sheet.
 */
private fun orderedLabel(line: PurchaseLine): String {
    val parts = mutableListOf(quantityText(line.quantity) + " ordered")
    if (line.receivedQuantity > 0) parts.add(quantityText(line.receivedQuantity) + " received")
    line.unitCost?.takeIf { it.isNotBlank() }?.let { parts.add(it + " each") }
    line.sellingPrice?.takeIf { it.isNotBlank() }?.let { parts.add("sells " + it) }
    line.sku.takeIf { it.isNotBlank() }?.let { parts.add(it) }
    return parts.joinToString(" · ")
}

@Composable
fun PurchasingScreen(
    modifier: Modifier = Modifier,
    viewModel: com.chmaba.pos.ui.screens.store.PurchasingViewModel =
        androidx.lifecycle.viewmodel.compose.viewModel(),
    // No endpoint supplies these yet, so the list stays empty rather than showing
    // sample rows that look like real stock.
    suggestions: List<ReorderSuggestion> = emptyList(),
    onCreateOrdersForSuggestions: () -> Unit = {},
    /** Whether the plan includes purchasing; creating a purchase order needs it. */
    planAllowsPurchasing: Boolean = true,
) {
    val orders = (viewModel.state as? com.chmaba.pos.data.store.LoadState.Ready)?.data.orEmpty()
    var filter by remember { mutableStateOf(PoFilter.All) }
    // The order form. The API has always taken a list of lines and a supplier; the form could only
    // ever send one line and never a supplier, so a delivery of five things became five orders.
    // Nothing is invented here - products and suppliers come from the server, and the refusal for a
    // variant product comes from the server too, naming it.
    var raising by remember { mutableStateOf(false) }
    var pickedProduct by remember { mutableStateOf("") }
    var pickedSupplier by remember { mutableStateOf("") }
    var quantity by remember { mutableStateOf("1") }
    var unitCost by remember { mutableStateOf("") }
    var sellingPrice by remember { mutableStateOf("") }
    val lines = remember { androidx.compose.runtime.mutableStateListOf<PoLine>() }
    // The order whose Receive was tapped: receiving cannot be undone, so it is confirmed first.
    var receivingOrder by remember { mutableStateOf<PurchaseOrder?>(null) }
    // And whose Cancel was tapped. Cancelling moves nothing, but it cannot be undone either.
    var cancellingOrder by remember { mutableStateOf<PurchaseOrder?>(null) }
    // The order whose row was tapped: the list already carries its lines, so no request is needed.
    // Held by id rather than by the object, so a corrected cost shows without reopening the sheet.
    var viewingId by remember { mutableStateOf<String?>(null) }
    // The open order being edited. Only an ordered or partly received order offers this.
    var editingId by remember { mutableStateOf<String?>(null) }

    viewingId?.let { id -> orders.firstOrNull { it.id == id } }?.let { order ->
        PurchaseOrderSheet(
            order = order,
            costingKey = viewModel.costing,
            costError = viewModel.costError,
            onClearCostError = { viewModel.clearCostError() },
            onCorrectCost = { line, unitCost, onCorrected ->
                viewModel.correctLineCost(
                    orderId = order.id,
                    productId = line.productId,
                    variantId = line.variantId,
                    unitCost = unitCost,
                    onCorrected = onCorrected,
                )
            },
            onEdit = {
                viewingId = null
                viewModel.clearUpdateResult()
                viewModel.loadFormOptions()
                editingId = order.id
            },
            onDismiss = {
                viewingId = null
                viewModel.clearCostError()
            },
        )
    }

    editingId?.let { id -> orders.firstOrNull { it.id == id } }?.let { order ->
        PurchaseOrderEditSheet(
            order = order,
            suppliers = viewModel.formSuppliers,
            updating = viewModel.updating,
            error = viewModel.updateError,
            onClearError = { viewModel.clearUpdateResult() },
            onDismiss = {
                editingId = null
                viewModel.clearUpdateResult()
            },
            onSave = { lines, supplierId, note ->
                viewModel.updateOrder(
                    orderId = order.id,
                    lines = lines,
                    supplierId = supplierId,
                    note = note,
                ) {
                    editingId = null
                }
            },
        )
    }

    if (raising) {
        androidx.compose.material3.ModalBottomSheet(
            onDismissRequest = { raising = false },
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .verticalScroll(rememberScrollState())
                    .padding(20.dp),
            ) {
                Text(
                    "Raise a purchase order",
                    color = ChmabaGray900,
                    fontSize = 16.sp,
                    fontWeight = FontWeight.ExtraBold,
                )
                Spacer(Modifier.height(4.dp))
                Text(
                    "What you are buying, and how many. The order is recorded as Ordered; the stock " +
                        "moves when it is received, not now.",
                    color = ChmabaGray500,
                    fontSize = 11.5.sp,
                    lineHeight = 16.sp,
                )
                Spacer(Modifier.height(14.dp))
                // A supplier is optional on the server, so "No supplier" is a real choice here
                // rather than a blank the reader has to guess about.
                Text("Supplier", color = ChmabaGray500, fontSize = 11.5.sp, fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(6.dp))
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    ChmabaButton(
                        onClick = { pickedSupplier = "" },
                        text = "No supplier",
                        variant = com.chmaba.pos.ui.components.ButtonVariant.Primary,
                        size = com.chmaba.pos.ui.components.ButtonSize.Small,
                        enabled = pickedSupplier.isNotEmpty(),
                    )
                    viewModel.formSuppliers.forEach { supplier ->
                        val id = supplier.id.orEmpty()
                        ChmabaButton(
                            onClick = { pickedSupplier = id },
                            text = supplier.name,
                            variant = com.chmaba.pos.ui.components.ButtonVariant.Primary,
                            size = com.chmaba.pos.ui.components.ButtonSize.Small,
                            enabled = id != pickedSupplier,
                        )
                    }
                }
                Spacer(Modifier.height(14.dp))
                Text("Product", color = ChmabaGray500, fontSize = 11.5.sp, fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(6.dp))
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    viewModel.formProducts.forEach { product ->
                        val name = product.name
                        val id = product.id ?: ""
                        ChmabaButton(
                            onClick = { pickedProduct = id },
                            text = name,
                            variant = com.chmaba.pos.ui.components.ButtonVariant.Primary,
                            size = com.chmaba.pos.ui.components.ButtonSize.Small,
                            // The picked one reads as pressed rather than as another choice.
                            enabled = id != pickedProduct,
                        )
                    }
                }
                Spacer(Modifier.height(10.dp))
                com.chmaba.pos.ui.components.ChmabaTextField(
                    value = quantity,
                    onValueChange = { quantity = it },
                    label = "Quantity",
                )
                Spacer(Modifier.height(10.dp))
                // What the store pays, not what it sells for. The API reads it back at receive and
                // records it as the stock's cost basis. It stays optional for ordinary stock, but a
                // serialized unit has no other basis, so that case requires it.
                val pickedForCost = viewModel.formProducts.firstOrNull { it.id == pickedProduct }
                val costProblem = unitCostProblem(unitCost) ?: serializedUnitCostProblem(pickedForCost?.trackSerials == true, unitCost)
                com.chmaba.pos.ui.components.ChmabaTextField(
                    value = unitCost,
                    onValueChange = { unitCost = it },
                    label = if (pickedForCost?.trackSerials == true) "Unit cost (required)" else "Unit cost (optional)",
                )
                Spacer(Modifier.height(10.dp))
                val sellingProblem = unitCostProblem(sellingPrice)
                com.chmaba.pos.ui.components.ChmabaTextField(
                    value = sellingPrice,
                    onValueChange = { sellingPrice = it },
                    label = "Selling price (optional)",
                )
                if (costProblem != null) {
                    Spacer(Modifier.height(6.dp))
                    Text(costProblem, color = ChmabaGray900, fontSize = 11.sp, lineHeight = 16.sp)
                }
                if (sellingProblem != null) {
                    Spacer(Modifier.height(6.dp))
                    Text("Selling price: $sellingProblem", color = ChmabaGray900, fontSize = 11.sp, lineHeight = 16.sp)
                }
                Spacer(Modifier.height(10.dp))
                ChmabaButton(
                    onClick = {
                        val picked = viewModel.formProducts.firstOrNull { it.id == pickedProduct }
                        val count = quantity.toIntOrNull() ?: 0
                        if (picked != null && count > 0) {
                            val next = withLine(
                                lines,
                                PoLine(
                                    productId = picked.id.orEmpty(),
                                    name = picked.name,
                                    quantity = count,
                                    unitCost = unitCost.trim().ifBlank { null },
                                    sellingPrice = sellingPrice.trim().ifBlank { null },
                                ),
                            )
                            lines.clear()
                            lines.addAll(next)
                            // Ready for the next thing in the same delivery.
                            pickedProduct = ""
                            quantity = "1"
                            unitCost = ""
                            sellingPrice = ""
                        }
                    },
                    text = "Add line",
                    modifier = Modifier.fillMaxWidth(),
                    variant = com.chmaba.pos.ui.components.ButtonVariant.Primary,
                    size = com.chmaba.pos.ui.components.ButtonSize.Small,
                    enabled = pickedProduct.isNotBlank() &&
                        (quantity.toIntOrNull() ?: 0) > 0 &&
                        costProblem == null &&
                        sellingProblem == null &&
                        !viewModel.creating,
                )
                if (lines.isNotEmpty()) {
                    Spacer(Modifier.height(14.dp))
                    Text("This order", color = ChmabaGray500, fontSize = 11.5.sp, fontWeight = FontWeight.Bold)
                    Spacer(Modifier.height(6.dp))
                    lines.forEach { line ->
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(bottom = 6.dp),
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Text(
                                "${line.quantity} · ${line.name}" +
                                    (if (line.unitCost != null) " · @${line.unitCost}" else "") +
                                    (if (line.sellingPrice != null) " · sells ${line.sellingPrice}" else ""),
                                color = ChmabaGray900,
                                fontSize = 12.sp,
                                fontWeight = FontWeight.Bold,
                                modifier = Modifier.weight(1f),
                            )
                            ChmabaButton(
                                onClick = {
                                    val next = withoutLine(lines, line.productId)
                                    lines.clear()
                                    lines.addAll(next)
                                },
                                text = "Remove",
                                size = com.chmaba.pos.ui.components.ButtonSize.Small,
                            )
                        }
                    }
                }
                Spacer(Modifier.height(16.dp))
                ChmabaButton(
                    onClick = {
                        viewModel.raiseOrder(lines.toList(), pickedSupplier.ifBlank { null }) {
                            raising = false
                            lines.clear()
                        }
                    },
                    text = when {
                        viewModel.creating -> "Raising…"
                        lines.size > 1 -> "Raise order · ${lineWording(lines.size)}"
                        else -> "Raise order"
                    },
                    modifier = Modifier.fillMaxWidth(),
                    variant = com.chmaba.pos.ui.components.ButtonVariant.Primary,
                    size = com.chmaba.pos.ui.components.ButtonSize.Large,
                    enabled = lines.isNotEmpty() && !viewModel.creating,
                )
                viewModel.createdReference?.let { made ->
                    Spacer(Modifier.height(10.dp))
                    Text(
                        "Raised " + made + ". It is on the list, marked Open.",
                        color = ChmabaGray900,
                        fontSize = 11.5.sp,
                        fontWeight = FontWeight.Bold,
                    )
                }
                viewModel.createError?.let { problem ->
                    Spacer(Modifier.height(10.dp))
                    Text(problem, color = ChmabaGray500, fontSize = 11.5.sp, lineHeight = 16.sp)
                }
                Spacer(Modifier.height(8.dp))
            }
        }
    }
    val visible = if (filter.status == null) orders else orders.filter { it.status == filter.status }

    // Receiving moves stock that no tap can put back, so it is asked about rather than assumed.
    receivingOrder?.let { order ->
        androidx.compose.material3.ModalBottomSheet(
            onDismissRequest = { receivingOrder = null },
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(20.dp),
            ) {
                Text(
                    "Receive " + order.reference + "?",
                    color = ChmabaGray900,
                    fontSize = 16.sp,
                    fontWeight = FontWeight.ExtraBold,
                )
                Spacer(Modifier.height(6.dp))
                Text(
                    "Every line goes onto the shelf and the order closes. This cannot be undone from here.",
                    color = ChmabaGray500,
                    fontSize = 11.5.sp,
                    lineHeight = 16.sp,
                )
                viewModel.receiveError?.let { problem ->
                    Spacer(Modifier.height(10.dp))
                    Text(problem, color = ChmabaGray900, fontSize = 11.5.sp, lineHeight = 16.sp)
                }
                Spacer(Modifier.height(16.dp))
                ChmabaButton(
                    onClick = {
                        viewModel.receive(order.id, order.reference) { receivingOrder = null }
                    },
                    text = if (viewModel.receiving == order.reference) "Receiving…" else "Receive it",
                    modifier = Modifier.fillMaxWidth(),
                    variant = ButtonVariant.Primary,
                    size = ButtonSize.Large,
                    enabled = viewModel.receiving == null,
                )
                Spacer(Modifier.height(8.dp))
                Text(
                    "Not yet",
                    color = ChmabaGray500,
                    fontSize = 12.5.sp,
                    fontWeight = FontWeight.Bold,
                    modifier = Modifier
                        .fillMaxWidth()
                        .clickable { receivingOrder = null }
                        .padding(vertical = 12.dp),
                )
            }
        }
    }

    // Cancelling moves no stock, but it cannot be undone from here either, so it is asked about too.
    cancellingOrder?.let { order ->
        androidx.compose.material3.ModalBottomSheet(
            onDismissRequest = { cancellingOrder = null },
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(20.dp),
            ) {
                Text(
                    "Cancel " + order.reference + "?",
                    color = ChmabaGray900,
                    fontSize = 16.sp,
                    fontWeight = FontWeight.ExtraBold,
                )
                Spacer(Modifier.height(6.dp))
                Text(
                    "It stays on the list, marked Cancelled, and can no longer be received. Nothing moves off or onto the shelf.",
                    color = ChmabaGray500,
                    fontSize = 11.5.sp,
                    lineHeight = 16.sp,
                )
                viewModel.cancelError?.let { problem ->
                    Spacer(Modifier.height(10.dp))
                    Text(problem, color = ChmabaGray900, fontSize = 11.5.sp, lineHeight = 16.sp)
                }
                Spacer(Modifier.height(16.dp))
                ChmabaButton(
                    onClick = {
                        viewModel.cancel(order.id, order.reference) { cancellingOrder = null }
                    },
                    text = if (viewModel.cancelling == order.reference) "Cancelling…" else "Cancel it",
                    modifier = Modifier.fillMaxWidth(),
                    variant = ButtonVariant.Primary,
                    size = ButtonSize.Large,
                    enabled = viewModel.cancelling == null,
                )
                Spacer(Modifier.height(8.dp))
                Text(
                    "Keep it",
                    color = ChmabaGray500,
                    fontSize = 12.5.sp,
                    fontWeight = FontWeight.Bold,
                    modifier = Modifier
                        .fillMaxWidth()
                        .clickable { cancellingOrder = null }
                        .padding(vertical = 12.dp),
                )
            }
        }
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(PurchasingBg)
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(
                    "Purchasing",
                    color = ChmabaGray900,
                    fontSize = 20.sp,
                    fontWeight = FontWeight.ExtraBold,
                    letterSpacing = (-0.05).sp,
                )
                Spacer(Modifier.height(2.dp))
                Text("Purchase orders and receiving.", color = ChmabaGray500, fontSize = 12.5.sp)
            }
            ChmabaButton(
                onClick = {
                    viewModel.clearCreateResult()
                    viewModel.loadFormOptions()
                    pickedProduct = ""
                    pickedSupplier = ""
                    quantity = "1"
                    unitCost = ""
                    sellingPrice = ""
                    lines.clear()
                    raising = true
                },
                text = "New PO",
                variant = ButtonVariant.Primary,
                size = ButtonSize.Small,
                // Creating a purchase order needs the purchasing feature. Disabling it
                // and saying why beats a form that only fails on submit.
                enabled = planAllowsPurchasing,
                leadingIcon = {
                    Icon(ChmabaIcons.Plus, contentDescription = null, tint = Color.White, modifier = Modifier.size(14.dp))
                },
            )
        }

        if (!planAllowsPurchasing) {
            Spacer(Modifier.height(10.dp))
            Text(
                "Your plan does not include purchasing, so purchase orders cannot be created here.",
                color = ChmabaGray500,
                fontSize = 11.sp,
                lineHeight = 15.sp,
            )
        }

        Spacer(Modifier.height(16.dp))

        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            MiniStat(
                label = "Open",
                value = orders.count { it.status == PurchaseStatus.Open || it.status == PurchaseStatus.Partial }.toString(),
                background = YellowSoft,
                modifier = Modifier.weight(1f),
            )
            MiniStat(
                label = "Received",
                value = orders.count { it.status == PurchaseStatus.Received }.toString(),
                background = Color(0xFFEFF9E6),
                modifier = Modifier.weight(1f),
            )
            MiniStat(
                label = "Draft",
                value = orders.count { it.status == PurchaseStatus.Draft }.toString(),
                background = ChmabaLavender,
                modifier = Modifier.weight(1f),
            )
        }

        Spacer(Modifier.height(14.dp))

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            PoFilter.entries.forEach { entry ->
                val active = entry == filter
                Box(
                    modifier = Modifier
                        .clip(RoundedCornerShape(9.dp))
                        .background(if (active) ChmabaBlue else ChmabaSurface)
                        .clickable { filter = entry }
                        .padding(horizontal = 12.dp, vertical = 7.dp),
                ) {
                    Text(
                        entry.label,
                        color = if (active) Color.White else ChmabaGray500,
                        fontSize = 11.sp,
                        fontWeight = FontWeight.Bold,
                    )
                }
            }
        }

        Spacer(Modifier.height(14.dp))

        Column(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(16.dp))
                .background(ChmabaSurface),
        ) {
            visible.forEachIndexed { index, order ->
                if (index > 0) {
                    Box(Modifier.fillMaxWidth().height(1.dp).background(RowDivider))
                }
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clickable { viewingId = order.id }
                        .padding(horizontal = 16.dp, vertical = 13.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(Modifier.weight(1f)) {
                        Text(
                            order.reference,
                            color = ChmabaGray900,
                            fontSize = 12.5.sp,
                            fontWeight = FontWeight.ExtraBold,
                        )
                        Spacer(Modifier.height(2.dp))
                        Text(
                            "${order.supplier} · ${lineWording(order.lineCount)} · ${order.date}",
                            color = ChmabaGray400,
                            fontSize = 10.sp,
                        )
                    }
                    ChmabaBadge(order.status.label, order.status.tone)
                    Spacer(Modifier.width(10.dp))
                    Text(
                        order.total,
                        color = ChmabaGray900,
                        fontSize = 12.5.sp,
                        fontWeight = FontWeight.ExtraBold,
                    )
                    // Only an ordered one can be received; the API answers 409 otherwise, and
                    // offering a button that always fails is worse than not offering it.
                    if (order.status == PurchaseStatus.Open) {
                        Spacer(Modifier.width(10.dp))
                        ChmabaButton(
                            onClick = { receivingOrder = order },
                            text = if (viewModel.receiving == order.reference) "Receiving…" else "Receive",
                            size = ButtonSize.Small,
                            enabled = viewModel.receiving == null,
                        )
                        Spacer(Modifier.width(6.dp))
                        // The safe way out of an order raised by mistake: nothing moves, so it needs
                        // no stock to come back and no shelf to agree with.
                        ChmabaButton(
                            onClick = { cancellingOrder = order },
                            text = if (viewModel.cancelling == order.reference) "Cancelling…" else "Cancel",
                            size = ButtonSize.Small,
                            enabled = viewModel.cancelling == null,
                        )
                    }
                }
            }
            com.chmaba.pos.ui.components.LoadStateNotice(
                state = viewModel.state,
                loadingMessage = "Loading purchase orders…",
                failedTitle = "Could not load purchases",
                onRetry = { viewModel.load() },
            )
            if (visible.isEmpty() && viewModel.state is com.chmaba.pos.data.store.LoadState.Ready) {
                Text(
                    "No purchase orders in this view.",
                    color = ChmabaGray400,
                    fontSize = 12.sp,
                    modifier = Modifier.padding(20.dp),
                )
            }
        }

        // Reorder suggestions need an inventory-derived source that no endpoint
        // exposes yet, so the card is hidden rather than shown empty behind a
        // "0 items" badge.
        if (suggestions.isNotEmpty()) {
            Spacer(Modifier.height(14.dp))

            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(16.dp))
                    .background(ChmabaSurface)
                    .padding(16.dp),
            ) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text("Reorder suggestions", color = ChmabaGray900, fontSize = 13.sp, fontWeight = FontWeight.ExtraBold)
                        Spacer(Modifier.height(2.dp))
                        Text("Derived from low stock", color = ChmabaGray400, fontSize = 10.sp)
                    }
                    ChmabaBadge("${suggestions.size} items", BadgeTone.Yellow)
                }

                Spacer(Modifier.height(12.dp))

                suggestions.forEachIndexed { index, suggestion ->
                    if (index > 0) Spacer(Modifier.height(10.dp))
                    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                        Text(
                            suggestion.productName,
                            color = ChmabaGray900,
                            fontSize = 12.sp,
                            fontWeight = FontWeight.Bold,
                            modifier = Modifier.weight(1f),
                        )
                        Text(
                            "${suggestion.onHand} left · order ${suggestion.suggestedQuantity}",
                            color = ChmabaGray500,
                            fontSize = 10.5.sp,
                        )
                    }
                }

                Spacer(Modifier.height(14.dp))
                ChmabaButton(
                    onClick = onCreateOrdersForSuggestions,
                    text = "Create purchase orders",
                    modifier = Modifier.fillMaxWidth(),
                    variant = ButtonVariant.Outline,
                )
            }
        }
        Spacer(Modifier.height(8.dp))
    }
}

@Composable
private fun PurchaseOrderEditSheet(
    order: PurchaseOrder,
    suppliers: List<com.chmaba.pos.data.store.SupplierDto>,
    updating: String?,
    error: String?,
    onClearError: () -> Unit,
    onDismiss: () -> Unit,
    onSave: (List<PoLine>, String?, String?) -> Unit,
) {
    val rows = remember(order.id) {
        androidx.compose.runtime.mutableStateListOf<PoEditLine>().also { list ->
            list.addAll(order.lines.map { line ->
                PoEditLine(
                    key = purchaseLineKey(line.productId, line.variantId),
                    productId = line.productId,
                    variantId = line.variantId,
                    name = line.name,
                    variant = line.variant,
                    quantity = quantityText(line.quantity),
                    unitCost = line.unitCost ?: "",
                    sellingPrice = line.sellingPrice ?: "",
                    receivedQuantity = line.receivedQuantity,
                )
            })
        }
    }
    var supplierId by remember(order.id) { mutableStateOf(order.supplierId ?: "") }
    var note by remember(order.id) { mutableStateOf(order.note ?: "") }
    val problem = editLinesProblem(rows.toList())
    androidx.compose.material3.ModalBottomSheet(onDismissRequest = onDismiss) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(20.dp),
        ) {
            Text(
                "Edit " + order.reference,
                color = ChmabaGray900,
                fontSize = 16.sp,
                fontWeight = FontWeight.ExtraBold,
            )
            Spacer(Modifier.height(4.dp))
            Text(
                "Change the supplier, note or lines before receiving. Received units keep their quantity; " +
                    "correct their cost from the order detail after saving.",
                color = ChmabaGray500,
                fontSize = 11.5.sp,
                lineHeight = 16.sp,
            )
            Spacer(Modifier.height(14.dp))
            Text("Supplier", color = ChmabaGray500, fontSize = 11.5.sp, fontWeight = FontWeight.Bold)
            Spacer(Modifier.height(6.dp))
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                ChmabaButton(
                    onClick = { supplierId = ""; onClearError() },
                    text = "No supplier",
                    variant = ButtonVariant.Primary,
                    size = ButtonSize.Small,
                    enabled = supplierId.isNotEmpty() && updating == null,
                )
                suppliers.forEach { supplier ->
                    val id = supplier.id.orEmpty()
                    ChmabaButton(
                        onClick = { supplierId = id; onClearError() },
                        text = supplier.name,
                        variant = ButtonVariant.Primary,
                        size = ButtonSize.Small,
                        enabled = id != supplierId && updating == null,
                    )
                }
                if (supplierId.isNotBlank() && suppliers.none { it.id == supplierId }) {
                    ChmabaButton(
                        onClick = {},
                        text = order.supplier,
                        variant = ButtonVariant.Primary,
                        size = ButtonSize.Small,
                        enabled = false,
                    )
                }
            }
            Spacer(Modifier.height(12.dp))
            com.chmaba.pos.ui.components.ChmabaTextField(
                value = note,
                onValueChange = { note = it; onClearError() },
                label = "Note (optional)",
                enabled = updating == null,
            )
            rows.forEachIndexed { index, line ->
                Spacer(Modifier.height(12.dp))
                Text(
                    line.name + (line.variant?.let { " - " + it } ?: ""),
                    color = ChmabaGray900,
                    fontSize = 12.sp,
                    fontWeight = FontWeight.Bold,
                )
                if (line.receivedQuantity > 0) {
                    Spacer(Modifier.height(2.dp))
                    Text(
                        quantityText(line.receivedQuantity) + " already received - cost is corrected from the order detail",
                        color = ChmabaGray400,
                        fontSize = 10.sp,
                        lineHeight = 14.sp,
                    )
                }
                Spacer(Modifier.height(6.dp))
                com.chmaba.pos.ui.components.ChmabaTextField(
                    value = line.quantity,
                    onValueChange = { value -> rows[index] = line.copy(quantity = value); onClearError() },
                    label = "Ordered quantity",
                    enabled = updating == null,
                )
                Spacer(Modifier.height(6.dp))
                com.chmaba.pos.ui.components.ChmabaTextField(
                    value = line.unitCost,
                    onValueChange = { value -> rows[index] = line.copy(unitCost = value); onClearError() },
                    label = if (line.receivedQuantity > 0) "Unit cost (received - locked)" else "Unit cost",
                    enabled = line.receivedQuantity <= 0 && updating == null,
                )
                Spacer(Modifier.height(6.dp))
                com.chmaba.pos.ui.components.ChmabaTextField(
                    value = line.sellingPrice,
                    onValueChange = { value -> rows[index] = line.copy(sellingPrice = value); onClearError() },
                    label = if (line.receivedQuantity > 0) "Selling price (received - locked)" else "Selling price (optional)",
                    enabled = line.receivedQuantity <= 0 && updating == null,
                )
            }
            Spacer(Modifier.height(12.dp))
            problem?.let {
                Text(it, color = ChmabaGray900, fontSize = 11.sp, lineHeight = 16.sp)
                Spacer(Modifier.height(8.dp))
            }
            error?.let {
                Text(it, color = ChmabaGray900, fontSize = 11.sp, lineHeight = 16.sp)
                Spacer(Modifier.height(8.dp))
            }
            ChmabaButton(
                onClick = {
                    onSave(
                        editLinesToPoLines(rows.toList()),
                        supplierId.ifBlank { null },
                        note.trim().ifBlank { null },
                    )
                },
                text = if (updating == order.id) "Saving..." else "Save changes",
                modifier = Modifier.fillMaxWidth(),
                variant = ButtonVariant.Primary,
                size = ButtonSize.Large,
                enabled = problem == null && updating == null,
            )
            Spacer(Modifier.height(8.dp))
            ChmabaButton(
                onClick = onDismiss,
                text = "Cancel",
                modifier = Modifier.fillMaxWidth(),
                variant = ButtonVariant.Outline,
                size = ButtonSize.Small,
                enabled = updating == null,
            )
            Spacer(Modifier.height(8.dp))
        }
    }
}

@Composable
private fun MiniStat(label: String, value: String, background: Color, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(14.dp))
            .background(background)
            .padding(11.dp),
    ) {
        Text(
            label.uppercase(),
            color = ChmabaGray500,
            fontSize = 8.sp,
            fontWeight = FontWeight.Bold,
            letterSpacing = 0.6.sp,
        )
        Spacer(Modifier.height(4.dp))
        Text(
            value,
            color = ChmabaGray900,
            fontSize = 18.sp,
            fontWeight = FontWeight.ExtraBold,
            letterSpacing = (-0.05).sp,
        )
    }
}
