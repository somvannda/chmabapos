package com.chmaba.pos.ui.screens.repairs

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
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
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.chmaba.pos.data.catalog.ProductDto
import com.chmaba.pos.data.orders.Session
import com.chmaba.pos.data.repairs.RepairOrderDto
import com.chmaba.pos.data.repairs.RepairOrderLineDto
import com.chmaba.pos.data.repairs.RepairsViewModel
import com.chmaba.pos.data.repairs.canCancelRepair
import com.chmaba.pos.data.repairs.canEditRepairLines
import com.chmaba.pos.data.repairs.repairStatusLabel
import com.chmaba.pos.data.store.LoadState
import com.chmaba.pos.data.store.OrderDto
import com.chmaba.pos.data.store.money
import com.google.zxing.BarcodeFormat
import com.google.zxing.EncodeHintType
import com.google.zxing.qrcode.QRCodeWriter
import com.chmaba.pos.ui.components.BadgeTone
import com.chmaba.pos.ui.components.ButtonSize
import com.chmaba.pos.ui.components.ButtonVariant
import com.chmaba.pos.ui.components.ChmabaBadge
import com.chmaba.pos.ui.components.ChmabaButton
import com.chmaba.pos.ui.components.ChmabaTextField
import com.chmaba.pos.ui.components.LoadStateNotice
import com.chmaba.pos.ui.icons.ChmabaIcons
import com.chmaba.pos.ui.theme.ChmabaGray500
import com.chmaba.pos.ui.theme.ChmabaGray700
import com.chmaba.pos.ui.theme.ChmabaGray900
import com.chmaba.pos.ui.theme.ChmabaRed
import com.chmaba.pos.ui.theme.ChmabaSurface

private val RepairsBg = Color(0xFFF7F7FA)
private val CardWhite = Color(0xFFFFFFFF)
private val RowDivider = Color(0xFFF2F2F5)

private fun statusTone(status: String): BadgeTone = when (status) {
    "intake" -> BadgeTone.Yellow
    "quoted", "approved", "in_progress" -> BadgeTone.Violet
    "ready" -> BadgeTone.Green
    "declined" -> BadgeTone.Red
    else -> BadgeTone.Neutral
}

/**
 * Repair orders: intake → quote → customer approval → repair → ready → collect.
 * Collecting builds a normal sale at the approved quote prices on the server;
 * parts are drawn from stock through that sale.
 */
@Composable
fun RepairsScreen(
    modifier: Modifier = Modifier,
    viewModel: RepairsViewModel = androidx.lifecycle.viewmodel.compose.viewModel(),
) {
    val state = viewModel.state
    val orders = (state as? LoadState.Ready)?.data.orEmpty()
    var filter by remember { mutableStateOf<String?>(null) }
    var createOpen by remember { mutableStateOf(false) }
    val filters = listOf(null, "intake", "quoted", "approved", "in_progress", "ready", "collected")
    val visible = if (filter == null) orders else orders.filter { it.status == filter }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(RepairsBg)
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 16.dp, vertical = 14.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Icon(ChmabaIcons.Receipt, contentDescription = null, tint = ChmabaGray900, modifier = Modifier.size(22.dp))
            Spacer(Modifier.width(8.dp))
            Column(modifier = Modifier.weight(1f)) {
                Text("Repairs", color = ChmabaGray900, fontSize = 22.sp, fontWeight = FontWeight.ExtraBold)
                Text("Intake, quote, repair and collection.", color = ChmabaGray500, fontSize = 11.5.sp)
            }
            ChmabaButton(
                onClick = { viewModel.refresh() },
                text = "Refresh",
                variant = ButtonVariant.Outline,
                size = ButtonSize.Small,
            )
            Spacer(Modifier.width(6.dp))
            ChmabaButton(
                onClick = {
                    viewModel.clearError()
                    createOpen = true
                },
                text = "New",
                variant = ButtonVariant.Primary,
                size = ButtonSize.Small,
            )
        }

        Spacer(Modifier.height(12.dp))
        Row(modifier = Modifier.horizontalScroll(rememberScrollState())) {
            filters.forEach { value ->
                ChmabaButton(
                    onClick = { filter = value },
                    text = if (value == null) "All ${orders.size}" else "${repairStatusLabel(value)} ${orders.count { it.status == value }}",
                    variant = if (filter == value) ButtonVariant.Primary else ButtonVariant.Outline,
                    size = ButtonSize.Small,
                    modifier = Modifier.padding(end = 6.dp),
                )
            }
        }
        Spacer(Modifier.height(10.dp))

        when (state) {
            is LoadState.Loading -> LoadStateNotice(
                state = state,
                loadingMessage = "Loading repair orders...",
                failedTitle = "Could not load repairs",
                onRetry = { viewModel.refresh() },
            )
            is LoadState.Failed -> LoadStateNotice(
                state = state,
                loadingMessage = "Loading repair orders...",
                failedTitle = "Could not load repairs",
                onRetry = { viewModel.refresh() },
            )
            is LoadState.Ready -> {
                if (visible.isEmpty()) {
                    Text(
                        if (filter == null) "No repair orders yet." else "No repairs in ${repairStatusLabel(filter ?: "").lowercase()}.",
                        color = ChmabaGray500,
                        fontSize = 12.sp,
                        modifier = Modifier.padding(vertical = 28.dp),
                    )
                } else {
                    visible.forEach { job ->
                        RepairRow(job, onClick = {
                            viewModel.clearError()
                            viewModel.open(job.id)
                        })
                        Spacer(Modifier.height(8.dp))
                    }
                }
            }
        }
    }

    if (createOpen) {
        CreateRepairDialog(
            busy = viewModel.busy,
            error = viewModel.actionError,
            onDismiss = {
                viewModel.clearError()
                createOpen = false
            },
            onCreate = { device, issue, serial ->
                viewModel.create(device, issue, serial) { createOpen = false }
            },
        )
    }
    viewModel.selected?.let { job ->
        RepairJobDialog(
            job = job,
            products = viewModel.products,
            busy = viewModel.busy,
            error = viewModel.actionError,
            pendingOrderId = viewModel.pendingOrderId,
            pendingInvoice = viewModel.pendingInvoice,
            onDismiss = { viewModel.close() },
            onAddLine = { kind, description, quantity, unitPrice, productId, serialNumber ->
                viewModel.addLine(job.id, kind, description, quantity, unitPrice, productId, serialNumber)
            },
            onRemoveLine = { lineId -> viewModel.removeLine(job.id, lineId) },
            onAction = { action -> viewModel.action(job.id, action) },
            onCollect = { labourProductId, method -> viewModel.collect(job.id, labourProductId, method) },
        )
    }
}

@Composable
private fun RepairRow(job: RepairOrderDto, onClick: () -> Unit) {
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .background(CardWhite, RoundedCornerShape(14.dp))
            .clickable(onClick = onClick)
            .padding(12.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(job.jobNumber, color = ChmabaGray900, fontSize = 13.sp, fontWeight = FontWeight.ExtraBold, modifier = Modifier.weight(1f))
            ChmabaBadge(text = repairStatusLabel(job.status), tone = statusTone(job.status))
        }
        Spacer(Modifier.height(4.dp))
        Text(job.deviceDescription, color = ChmabaGray700, fontSize = 12.sp, fontWeight = FontWeight.SemiBold)
        Text(job.issue, color = ChmabaGray500, fontSize = 11.sp, maxLines = 2)
        Spacer(Modifier.height(4.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(job.customerName ?: "Walk-in", color = ChmabaGray500, fontSize = 11.sp, modifier = Modifier.weight(1f))
            Text(
                job.quoteTotal?.let { money(it, Session.currencyCode) } ?: "No quote",
                color = ChmabaGray700,
                fontSize = 12.sp,
                fontWeight = FontWeight.ExtraBold,
            )
        }
    }
}

@Composable
private fun CreateRepairDialog(
    busy: Boolean,
    error: String?,
    onDismiss: () -> Unit,
    onCreate: (device: String, issue: String, serial: String?) -> Unit,
) {
    var device by remember { mutableStateOf("") }
    var issue by remember { mutableStateOf("") }
    var serial by remember { mutableStateOf("") }
    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = ChmabaSurface,
        title = { Text("New repair order", color = ChmabaGray900, fontSize = 16.sp, fontWeight = FontWeight.ExtraBold) },
        text = {
            Column {
                if (error != null) {
                    Text(error, color = ChmabaRed, fontSize = 11.5.sp)
                    Spacer(Modifier.height(8.dp))
                }
                ChmabaTextField(value = device, onValueChange = { device = it }, label = "Device", placeholder = "e.g. MacBook Pro 14\"")
                Spacer(Modifier.height(8.dp))
                ChmabaTextField(value = issue, onValueChange = { issue = it }, label = "Reported issue", placeholder = "e.g. No power")
                Spacer(Modifier.height(8.dp))
                ChmabaTextField(value = serial, onValueChange = { serial = it }, label = "Serial number (optional)", placeholder = "If printed on the unit")
            }
        },
        confirmButton = {
            ChmabaButton(
                onClick = { onCreate(device, issue, serial.takeIf { it.isNotBlank() }) },
                text = if (busy) "Opening..." else "Open repair order",
                variant = ButtonVariant.Primary,
                size = ButtonSize.Small,
                enabled = !busy && device.isNotBlank() && issue.isNotBlank(),
            )
        },
        dismissButton = {
            ChmabaButton(onClick = onDismiss, text = "Cancel", variant = ButtonVariant.Outline, size = ButtonSize.Small)
        },
    )
}

@Composable
private fun RepairJobDialog(
    job: RepairOrderDto,
    products: List<ProductDto>,
    busy: Boolean,
    error: String?,
    pendingOrderId: String?,
    pendingInvoice: OrderDto?,
    onDismiss: () -> Unit,
    onAddLine: (kind: String, description: String, quantity: String, unitPrice: String, productId: String?, serialNumber: String?) -> Unit,
    onRemoveLine: (lineId: String) -> Unit,
    onAction: (action: String) -> Unit,
    onCollect: (labourProductId: String?, paymentMethod: String) -> Unit,
) {
    val editable = canEditRepairLines(job.status)
    val partProducts = products
    val labourProducts = products.filter { it.trackInventory == false && it.trackSerials != true }

    var kind by remember(job.id) { mutableStateOf("labour") }
    var description by remember(job.id) { mutableStateOf("") }
    var quantity by remember(job.id) { mutableStateOf("1") }
    var price by remember(job.id) { mutableStateOf("") }
    var productId by remember(job.id) { mutableStateOf<String?>(null) }
    var serialNumber by remember(job.id) { mutableStateOf("") }
    var labourProductId by remember(job.id) { mutableStateOf<String?>(null) }
    var paymentMethod by remember(job.id) { mutableStateOf("cash") }
    val selectedPart = products.firstOrNull { it.id == productId }
    val needsSerial = kind == "part" && selectedPart?.trackSerials == true
    val awaitingQr = job.status == "ready" && !job.shopOwned && pendingOrderId != null
    val qrValue = pendingInvoice?.payments?.firstNotNullOfOrNull { payment -> payment.qrString?.takeIf { it.isNotBlank() } }.orEmpty()

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = ChmabaSurface,
        title = {
            Column {
                Text("${job.jobNumber} · ${job.deviceDescription}", color = ChmabaGray900, fontSize = 15.sp, fontWeight = FontWeight.ExtraBold)
                Text(job.customerName ?: "Walk-in customer", color = ChmabaGray500, fontSize = 11.sp)
            }
        },
        text = {
            Column(modifier = Modifier.verticalScroll(rememberScrollState())) {
                if (error != null) {
                    Text(error, color = ChmabaRed, fontSize = 11.5.sp)
                    Spacer(Modifier.height(8.dp))
                }
                Row(verticalAlignment = Alignment.CenterVertically) {
                    ChmabaBadge(text = repairStatusLabel(job.status), tone = statusTone(job.status))
                    Spacer(Modifier.width(8.dp))
                    Text(
                        job.quoteTotal?.let { "Quote ${money(it, Session.currencyCode)}" } ?: "Not quoted yet",
                        color = ChmabaGray700,
                        fontSize = 11.5.sp,
                        fontWeight = FontWeight.Bold,
                    )
                }
                Spacer(Modifier.height(8.dp))
                Text("Issue", color = ChmabaGray500, fontSize = 10.sp, fontWeight = FontWeight.Bold)
                Text(job.issue, color = ChmabaGray900, fontSize = 12.sp)
                job.diagnosis?.takeIf { it.isNotBlank() }?.let {
                    Spacer(Modifier.height(6.dp))
                    Text("Diagnosis", color = ChmabaGray500, fontSize = 10.sp, fontWeight = FontWeight.Bold)
                    Text(it, color = ChmabaGray900, fontSize = 12.sp)
                }

                Spacer(Modifier.height(10.dp))
                Text("Quote lines", color = ChmabaGray900, fontSize = 12.sp, fontWeight = FontWeight.ExtraBold)
                if (job.lines.isEmpty()) {
                    Text("No lines yet.", color = ChmabaGray500, fontSize = 11.sp, modifier = Modifier.padding(vertical = 6.dp))
                }
                job.lines.forEach { line ->
                    LineRow(line, editable = editable, busy = busy, onRemove = { onRemoveLine(line.id) })
                }

                if (editable) {
                    Spacer(Modifier.height(8.dp))
                    Row(modifier = Modifier.horizontalScroll(rememberScrollState())) {
                        listOf("labour", "part", "fee").forEach { option ->
                            ChmabaButton(
                                onClick = { kind = option },
                                text = option.replaceFirstChar { it.uppercase() },
                                variant = if (kind == option) ButtonVariant.Primary else ButtonVariant.Outline,
                                size = ButtonSize.Small,
                                modifier = Modifier.padding(end = 6.dp),
                            )
                        }
                    }
                    if (kind == "part") {
                        Spacer(Modifier.height(6.dp))
                        Row(modifier = Modifier.horizontalScroll(rememberScrollState())) {
                            partProducts.forEach { product ->
                                val selected = productId == product.id
                                ChmabaButton(
                                    onClick = {
                                        productId = product.id
                                        serialNumber = ""
                                        if (product.trackSerials == true) quantity = "1"
                                        if (description.isBlank()) description = product.name
                                    },
                                    text = product.name,
                                    variant = if (selected) ButtonVariant.Primary else ButtonVariant.Outline,
                                    size = ButtonSize.Small,
                                    modifier = Modifier.padding(end = 6.dp),
                                )
                            }
                        }
                    }
                    if (needsSerial) {
                        Spacer(Modifier.height(6.dp))
                        ChmabaTextField(value = serialNumber, onValueChange = { serialNumber = it }, label = "Part serial number")
                    }
                    Spacer(Modifier.height(6.dp))
                    ChmabaTextField(value = description, onValueChange = { description = it }, label = "Description")
                    Spacer(Modifier.height(6.dp))
                    Row {
                        ChmabaTextField(
                            value = if (needsSerial) "1" else quantity,
                            onValueChange = { quantity = it },
                            label = "Qty",
                            enabled = !needsSerial,
                            modifier = Modifier.weight(1f),
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                        )
                        Spacer(Modifier.width(6.dp))
                        ChmabaTextField(
                            value = price,
                            onValueChange = { price = it },
                            label = "Price",
                            modifier = Modifier.weight(1f),
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                        )
                    }
                    Spacer(Modifier.height(6.dp))
                    ChmabaButton(
                        onClick = {
                            onAddLine(kind, description, quantity, price, productId, serialNumber)
                            description = ""
                            quantity = "1"
                            price = ""
                            productId = null
                            serialNumber = ""
                        },
                        text = "Add line",
                        variant = ButtonVariant.Outline,
                        size = ButtonSize.Small,
                        enabled = !busy && description.isNotBlank() && price.isNotBlank(),
                    )
                }

                Spacer(Modifier.height(12.dp))
                Row(modifier = Modifier.horizontalScroll(rememberScrollState())) {
                    when (job.status) {
                        "intake" -> ChmabaButton(
                            onClick = { onAction("quote") },
                            text = "Submit quote",
                            variant = ButtonVariant.Primary,
                            size = ButtonSize.Small,
                            enabled = !busy && job.lines.isNotEmpty(),
                        )
                        "quoted" -> {
                            ChmabaButton(onClick = { onAction("approve") }, text = "Customer approved", variant = ButtonVariant.Primary, size = ButtonSize.Small, enabled = !busy)
                            Spacer(Modifier.width(6.dp))
                            ChmabaButton(onClick = { onAction("decline") }, text = "Decline", variant = ButtonVariant.Outline, size = ButtonSize.Small, enabled = !busy)
                        }
                        "approved" -> ChmabaButton(onClick = { onAction("start") }, text = "Start repair", variant = ButtonVariant.Primary, size = ButtonSize.Small, enabled = !busy)
                        "in_progress" -> ChmabaButton(onClick = { onAction("ready") }, text = "Mark ready", variant = ButtonVariant.Primary, size = ButtonSize.Small, enabled = !busy)
                    }
                    if (canCancelRepair(job.status)) {
                        Spacer(Modifier.width(6.dp))
                        ChmabaButton(onClick = { onAction("cancel") }, text = "Cancel job", variant = ButtonVariant.Outline, size = ButtonSize.Small, enabled = !busy)
                    }
                }

                if (job.status == "ready" && job.shopOwned) {
                    Spacer(Modifier.height(10.dp))
                    Text("Shop-owned unit", color = ChmabaGray900, fontSize = 12.sp, fontWeight = FontWeight.ExtraBold)
                    Spacer(Modifier.height(4.dp))
                    Text("Return it to stock to consume the parts and capitalise their cost into the unit's refurb cost. No customer invoice is created.", color = ChmabaGray500, fontSize = 10.5.sp)
                    Spacer(Modifier.height(8.dp))
                    ChmabaButton(
                        onClick = { onAction("return-to-stock") },
                        text = "Return to stock",
                        variant = ButtonVariant.Primary,
                        size = ButtonSize.Small,
                        enabled = !busy,
                        modifier = Modifier.fillMaxWidth(),
                    )
                } else if (job.status == "ready" && awaitingQr) {
                    Spacer(Modifier.height(10.dp))
                    Text("Awaiting KHQR payment", color = ChmabaGray900, fontSize = 12.sp, fontWeight = FontWeight.ExtraBold)
                    Spacer(Modifier.height(4.dp))
                    Text(
                        pendingInvoice?.let { "Invoice ${it.orderNumber ?: ""} · ${money(it.total ?: "0.00", Session.currencyCode)}" } ?: "Preparing the payment QR...",
                        color = ChmabaGray700,
                        fontSize = 11.sp,
                        fontWeight = FontWeight.Bold,
                    )
                    Spacer(Modifier.height(8.dp))
                    if (qrValue.isNotBlank()) {
                        Column(modifier = Modifier.fillMaxWidth(), horizontalAlignment = Alignment.CenterHorizontally) {
                            QrCodeImage(qrValue)
                            Spacer(Modifier.height(6.dp))
                            Text(
                                "Scan to pay. This repair is collected automatically once the payment settles.",
                                color = ChmabaGray500,
                                fontSize = 10.sp,
                                textAlign = TextAlign.Center,
                            )
                        }
                    } else {
                        Text("Preparing the payment QR...", color = ChmabaGray500, fontSize = 10.5.sp)
                    }
                    Spacer(Modifier.height(6.dp))
                    Text(
                        "To take payment another way, cancel invoice ${pendingInvoice?.orderNumber ?: "this invoice"} in Orders first.",
                        color = ChmabaGray500,
                        fontSize = 10.sp,
                    )
                } else if (job.status == "ready") {
                    Spacer(Modifier.height(10.dp))
                    Text("Collect payment", color = ChmabaGray900, fontSize = 12.sp, fontWeight = FontWeight.ExtraBold)
                    if (labourProducts.isNotEmpty()) {
                        Spacer(Modifier.height(6.dp))
                        Text("Labour product", color = ChmabaGray500, fontSize = 10.sp, fontWeight = FontWeight.Bold)
                        Spacer(Modifier.height(4.dp))
                        Row(modifier = Modifier.horizontalScroll(rememberScrollState())) {
                            labourProducts.forEach { product ->
                                ChmabaButton(
                                    onClick = { labourProductId = product.id },
                                    text = product.name,
                                    variant = if (labourProductId == product.id) ButtonVariant.Primary else ButtonVariant.Outline,
                                    size = ButtonSize.Small,
                                    modifier = Modifier.padding(end = 6.dp),
                                )
                            }
                        }
                    }
                    Spacer(Modifier.height(6.dp))
                    Row(modifier = Modifier.horizontalScroll(rememberScrollState())) {
                        listOf("cash" to "Cash", "card" to "Card", "bank" to "Bank", "khqr" to "KHQR").forEach { (value, label) ->
                            ChmabaButton(
                                onClick = { paymentMethod = value },
                                text = label,
                                variant = if (paymentMethod == value) ButtonVariant.Primary else ButtonVariant.Outline,
                                size = ButtonSize.Small,
                                modifier = Modifier.padding(end = 6.dp),
                            )
                        }
                    }
                    if (paymentMethod == "khqr") {
                        Spacer(Modifier.height(6.dp))
                        Text("Creates a KHQR payment request. The job is collected when the QR is paid.", color = ChmabaGray500, fontSize = 10.sp)
                    }
                    Spacer(Modifier.height(8.dp))
                    ChmabaButton(
                        onClick = { onCollect(labourProductId, paymentMethod) },
                        text = "Collect payment",
                        variant = ButtonVariant.Primary,
                        size = ButtonSize.Small,
                        enabled = !busy && labourProducts.isNotEmpty(),
                        modifier = Modifier.fillMaxWidth(),
                    )
                }

                if (job.events.isNotEmpty()) {
                    Spacer(Modifier.height(12.dp))
                    Text("History", color = ChmabaGray900, fontSize = 12.sp, fontWeight = FontWeight.ExtraBold)
                    job.events.forEach { event ->
                        val prefix = event.fromStatus?.let { "$it → " } ?: ""
                        Text(
                            prefix + event.toStatus + (event.note?.let { " · $it" } ?: ""),
                            color = ChmabaGray500,
                            fontSize = 10.5.sp,
                            modifier = Modifier.padding(top = 3.dp),
                        )
                    }
                }
            }
        },
        confirmButton = {
            ChmabaButton(onClick = onDismiss, text = "Close", variant = ButtonVariant.Outline, size = ButtonSize.Small)
        },
    )
}

@Composable
private fun QrCodeImage(value: String, size: Int = 220) {
    val bitmap = remember(value) {
        runCatching {
            val matrix = QRCodeWriter().encode(
                value,
                BarcodeFormat.QR_CODE,
                size * 2,
                size * 2,
                mapOf<EncodeHintType, Any>(EncodeHintType.MARGIN to 1),
            )
            val width = matrix.width
            val height = matrix.height
            val pixels = IntArray(width * height)
            for (y in 0 until height) {
                val row = y * width
                for (x in 0 until width) {
                    pixels[row + x] = if (matrix[x, y]) android.graphics.Color.BLACK else android.graphics.Color.WHITE
                }
            }
            android.graphics.Bitmap.createBitmap(pixels, width, height, android.graphics.Bitmap.Config.ARGB_8888)
        }.getOrNull()
    }
    if (bitmap != null) {
        Image(bitmap = bitmap.asImageBitmap(), contentDescription = "KHQR payment code", modifier = Modifier.size(size.dp))
    } else {
        Text("Could not draw the payment QR", color = ChmabaGray500, fontSize = 10.5.sp)
    }
}

@Composable
private fun LineRow(line: RepairOrderLineDto, editable: Boolean, busy: Boolean, onRemove: () -> Unit) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(top = 4.dp)
            .background(Color(0xFFFAFAFD), RoundedCornerShape(8.dp))
            .padding(horizontal = 8.dp, vertical = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(modifier = Modifier.weight(1f)) {
            Text("${line.kind.replaceFirstChar { it.uppercase() }} · ${line.description}" + (line.serialNumber?.takeIf { it.isNotBlank() }?.let { " · #$it" } ?: ""), color = ChmabaGray900, fontSize = 11.5.sp, fontWeight = FontWeight.SemiBold)
            Text(
                "× ${line.quantity} · ${money(line.unitPrice, Session.currencyCode)}",
                color = ChmabaGray500,
                fontSize = 10.5.sp,
            )
        }
        Text(money(line.lineTotal, Session.currencyCode), color = ChmabaGray900, fontSize = 11.5.sp, fontWeight = FontWeight.ExtraBold)
        if (editable) {
            Spacer(Modifier.width(6.dp))
            ChmabaButton(
                onClick = onRemove,
                text = "Remove",
                variant = ButtonVariant.Outline,
                size = ButtonSize.Small,
                enabled = !busy,
            )
        }
    }
}
