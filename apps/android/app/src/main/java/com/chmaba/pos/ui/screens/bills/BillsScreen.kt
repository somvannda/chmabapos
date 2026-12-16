package com.chmaba.pos.ui.screens.bills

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
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.chmaba.pos.data.bills.BillState
import com.chmaba.pos.data.bills.BillsViewModel
import com.chmaba.pos.data.bills.SupplierBillCreateBody
import com.chmaba.pos.data.bills.SupplierBillDto
import com.chmaba.pos.data.bills.SupplierBillPayBody
import com.chmaba.pos.data.expenses.ExpenseCategoryDto
import com.chmaba.pos.data.store.LoadState
import com.chmaba.pos.data.store.money
import com.chmaba.pos.ui.components.BadgeTone
import com.chmaba.pos.ui.components.ButtonSize
import com.chmaba.pos.ui.components.ButtonVariant
import com.chmaba.pos.ui.components.ChmabaBadge
import com.chmaba.pos.ui.components.ChmabaButton
import com.chmaba.pos.ui.components.ChmabaTextField
import com.chmaba.pos.ui.components.LoadStateNotice
import com.chmaba.pos.ui.icons.ChmabaIcons
import com.chmaba.pos.ui.theme.ChmabaBlue
import com.chmaba.pos.ui.theme.ChmabaGray400
import com.chmaba.pos.ui.theme.ChmabaGray500
import com.chmaba.pos.ui.theme.ChmabaGray900
import com.chmaba.pos.ui.theme.ChmabaLavender
import com.chmaba.pos.ui.theme.ChmabaLimeLight
import com.chmaba.pos.ui.theme.ChmabaRed
import com.chmaba.pos.ui.theme.ChmabaSurface
import java.text.SimpleDateFormat
import java.util.Calendar
import java.util.Locale

private val BillsBg = Color(0xFFF7F7FA)
private val RowDivider = Color(0xFFF2F2F5)
private val YellowSoft = Color(0xFFFFF6DF)
private val RedSoft = Color(0xFFFFF0EE)

private val TABS = listOf("open" to "Open", "overdue" to "Overdue", "all" to "All", "paid" to "Paid", "void" to "Void")
private val PAYMENT_METHODS = listOf(
    "cash" to "Cash",
    "khqr" to "KHQR",
    "bank" to "Bank",
    "card" to "Card",
    "other" to "Other",
)

private fun todayIso(): String {
    val calendar = Calendar.getInstance()
    return "%04d-%02d-%02d".format(
        calendar.get(Calendar.YEAR),
        calendar.get(Calendar.MONTH) + 1,
        calendar.get(Calendar.DAY_OF_MONTH),
    )
}

private fun addDays(iso: String, days: Int): String {
    return try {
        val format = SimpleDateFormat("yyyy-MM-dd", Locale.US)
        val parsed = format.parse(iso) ?: return iso
        val calendar = Calendar.getInstance()
        calendar.time = parsed
        calendar.add(Calendar.DAY_OF_MONTH, days)
        format.format(calendar.time)
    } catch (_: Exception) {
        iso
    }
}

private fun billTone(state: BillState): BadgeTone = when (state) {
    BillState.Open -> BadgeTone.Blue
    BillState.Overdue -> BadgeTone.Red
    BillState.Paid -> BadgeTone.Green
    BillState.Void -> BadgeTone.Neutral
}

private fun billLabel(bill: SupplierBillDto, state: BillState): String = when (state) {
    BillState.Overdue -> "Overdue ${bill.daysOverdue}d"
    else -> state.label
}

@Composable
fun BillsScreen(
    modifier: Modifier = Modifier,
    viewModel: BillsViewModel = androidx.lifecycle.viewmodel.compose.viewModel(),
) {
    val bills = (viewModel.state as? LoadState.Ready)?.data.orEmpty()
    val report = viewModel.report
    val currency = report?.currencyCode ?: bills.firstOrNull()?.currencyCode ?: "USD"

    var formOpen by remember { mutableStateOf(false) }
    var editing by remember { mutableStateOf<SupplierBillDto?>(null) }
    var actionTarget by remember { mutableStateOf<SupplierBillDto?>(null) }
    var payTarget by remember { mutableStateOf<SupplierBillDto?>(null) }
    var voidTarget by remember { mutableStateOf<SupplierBillDto?>(null) }

    if (formOpen) {
        BillFormDialog(
            bill = editing,
            categories = viewModel.categories,
            saving = viewModel.saving,
            error = viewModel.saveError,
            onDismiss = {
                viewModel.clearErrors()
                formOpen = false
                editing = null
            },
            onSave = { body ->
                viewModel.save(editing?.id, body) {
                    formOpen = false
                    editing = null
                }
            },
        )
    }

    payTarget?.let { bill ->
        PayBillDialog(
            bill = bill,
            saving = viewModel.saving,
            error = viewModel.actionError,
            onDismiss = {
                viewModel.clearErrors()
                payTarget = null
            },
            onPay = { body ->
                viewModel.pay(bill.id, body) { payTarget = null }
            },
        )
    }

    actionTarget?.let { bill ->
        val state = BillState.of(bill)
        AlertDialog(
            onDismissRequest = { actionTarget = null },
            containerColor = ChmabaSurface,
            title = { Text(bill.vendorName, color = ChmabaGray900, fontSize = 16.sp, fontWeight = FontWeight.ExtraBold) },
            text = {
                Column {
                    Text(
                        "${bill.invoiceNumber} · ${bill.categoryName} · due ${bill.dueOn}",
                        color = ChmabaGray500,
                        fontSize = 11.5.sp,
                        lineHeight = 16.sp,
                    )
                    Spacer(Modifier.height(6.dp))
                    Text(
                        when (state) {
                            BillState.Paid -> "Paid ${bill.paidOn ?: ""} · recorded as an expense"
                            BillState.Void -> "This bill was voided."
                            BillState.Overdue -> "${bill.daysOverdue} day(s) overdue"
                            BillState.Open -> "Due ${bill.dueOn}"
                        },
                        color = if (state == BillState.Overdue) ChmabaRed else ChmabaGray500,
                        fontSize = 11.5.sp,
                    )
                    Spacer(Modifier.height(12.dp))
                    if (state == BillState.Open || state == BillState.Overdue) {
                        ChmabaButton(
                            onClick = { actionTarget = null; payTarget = bill },
                            text = "Pay bill",
                            variant = ButtonVariant.Primary,
                            size = ButtonSize.Small,
                            modifier = Modifier.fillMaxWidth(),
                        )
                        Spacer(Modifier.height(8.dp))
                        ChmabaButton(
                            onClick = { actionTarget = null; editing = bill; formOpen = true },
                            text = "Edit",
                            variant = ButtonVariant.Outline,
                            size = ButtonSize.Small,
                            modifier = Modifier.fillMaxWidth(),
                        )
                        Spacer(Modifier.height(8.dp))
                        ChmabaButton(
                            onClick = { actionTarget = null; voidTarget = bill },
                            text = "Void bill",
                            variant = ButtonVariant.Danger,
                            size = ButtonSize.Small,
                            modifier = Modifier.fillMaxWidth(),
                        )
                    }
                }
            },
            confirmButton = {
                ChmabaButton(onClick = { actionTarget = null }, text = "Close", variant = ButtonVariant.Ghost, size = ButtonSize.Small)
            },
        )
    }

    voidTarget?.let { bill ->
        AlertDialog(
            onDismissRequest = { voidTarget = null },
            containerColor = ChmabaSurface,
            title = { Text("Void this bill?", color = ChmabaGray900, fontSize = 16.sp, fontWeight = FontWeight.ExtraBold) },
            text = { Text("${bill.vendorName} · ${bill.invoiceNumber} will be removed from open bills and the due report. No expense is created.", color = ChmabaGray500, fontSize = 11.5.sp, lineHeight = 16.sp) },
            confirmButton = {
                ChmabaButton(
                    onClick = { voidTarget = null; viewModel.void(bill.id) },
                    text = "Void bill",
                    variant = ButtonVariant.Danger,
                    size = ButtonSize.Small,
                )
            },
            dismissButton = {
                ChmabaButton(onClick = { voidTarget = null }, text = "Cancel", variant = ButtonVariant.Ghost, size = ButtonSize.Small)
            },
        )
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(BillsBg)
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text("Bills", color = ChmabaGray900, fontSize = 20.sp, fontWeight = FontWeight.ExtraBold, letterSpacing = (-0.05).sp)
                Spacer(Modifier.height(2.dp))
                Text("Vendor invoices, due dates and payments.", color = ChmabaGray500, fontSize = 12.5.sp)
            }
            ChmabaButton(
                onClick = { editing = null; viewModel.clearErrors(); formOpen = true },
                text = "Record",
                variant = ButtonVariant.Primary,
                size = ButtonSize.Small,
                enabled = viewModel.categories.isNotEmpty(),
                leadingIcon = {
                    Icon(ChmabaIcons.Plus, contentDescription = null, tint = Color.White, modifier = Modifier.size(14.dp))
                },
            )
        }

        Spacer(Modifier.height(14.dp))

        Row(horizontalArrangement = Arrangement.spacedBy(9.dp)) {
            SummaryTile("OPEN", money(report?.totalOpen ?: "0.00", currency), "${report?.openCount ?: 0} unpaid", ChmabaLavender, Modifier.weight(1f))
            SummaryTile("OVERDUE", money(report?.totalOverdue ?: "0.00", currency), "${report?.overdueCount ?: 0} late", YellowSoft, Modifier.weight(1f))
            SummaryTile("DUE 30D", money(report?.totalDueSoon ?: "0.00", currency), "${report?.dueSoonCount ?: 0} coming", ChmabaLimeLight, Modifier.weight(1f))
        }

        val aging = report?.aging.orEmpty()
        if (aging.isNotEmpty()) {
            Spacer(Modifier.height(10.dp))
            Row(
                modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                aging.forEach { bucket ->
                    val overdue = bucket.label != "Current" && (bucket.amount.toDoubleOrNull() ?: 0.0) > 0.0
                    Column(
                        modifier = Modifier
                            .width(128.dp)
                            .clip(RoundedCornerShape(12.dp))
                            .background(if (overdue) RedSoft else ChmabaSurface)
                            .padding(horizontal = 10.dp, vertical = 9.dp),
                    ) {
                        Text(bucket.label.uppercase(), color = ChmabaGray400, fontSize = 8.5.sp, fontWeight = FontWeight.Bold)
                        Spacer(Modifier.height(2.dp))
                        Text(money(bucket.amount, currency), color = if (overdue) ChmabaRed else ChmabaGray900, fontSize = 12.sp, fontWeight = FontWeight.ExtraBold, maxLines = 1)
                        Text("${bucket.count} bill" + if (bucket.count == 1) "" else "s", color = ChmabaGray400, fontSize = 9.sp)
                    }
                }
            }
        }

        Spacer(Modifier.height(12.dp))

        Row(modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            TABS.forEach { (key, label) ->
                val active = viewModel.tab == key
                Box(
                    modifier = Modifier
                        .clip(RoundedCornerShape(9.dp))
                        .background(if (active) ChmabaBlue else ChmabaSurface)
                        .clickable { viewModel.selectTab(key) }
                        .padding(horizontal = 12.dp, vertical = 7.dp),
                ) {
                    Text(label, color = if (active) Color.White else ChmabaGray500, fontSize = 11.sp, fontWeight = FontWeight.Bold)
                }
            }
        }

        Spacer(Modifier.height(12.dp))

        if (viewModel.actionError != null && payTarget == null) {
            Text(
                viewModel.actionError ?: "",
                color = ChmabaRed,
                fontSize = 11.sp,
                lineHeight = 15.sp,
                modifier = Modifier.padding(bottom = 8.dp),
            )
        }

        Column(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(16.dp))
                .background(ChmabaSurface),
        ) {
            bills.forEachIndexed { index, bill ->
                if (index > 0) Box(Modifier.fillMaxWidth().height(1.dp).background(RowDivider))
                val state = BillState.of(bill)
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clickable { actionTarget = bill }
                        .padding(horizontal = 16.dp, vertical = 12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(Modifier.weight(1f)) {
                        Text(bill.vendorName, color = ChmabaGray900, fontSize = 12.5.sp, fontWeight = FontWeight.Bold)
                        Spacer(Modifier.height(2.dp))
                        Text("${bill.invoiceNumber} · ${bill.categoryName}", color = ChmabaGray400, fontSize = 10.sp, maxLines = 1)
                        Spacer(Modifier.height(2.dp))
                        Text(
                            when (state) {
                                BillState.Paid -> "Paid ${bill.paidOn ?: ""}"
                                BillState.Void -> "Void"
                                else -> "Issued ${bill.issuedOn} · due ${bill.dueOn}"
                            },
                            color = ChmabaGray400,
                            fontSize = 10.sp,
                        )
                    }
                    Spacer(Modifier.width(10.dp))
                    Column(horizontalAlignment = Alignment.End) {
                        Text(money(bill.amount, bill.currencyCode), color = ChmabaGray900, fontSize = 12.5.sp, fontWeight = FontWeight.ExtraBold)
                        Spacer(Modifier.height(4.dp))
                        ChmabaBadge(billLabel(bill, state), billTone(state))
                    }
                }
            }
            LoadStateNotice(
                state = viewModel.state,
                loadingMessage = "Loading bills…",
                failedTitle = "Could not load bills",
                onRetry = { viewModel.load() },
            )
            if (bills.isEmpty() && viewModel.state is LoadState.Ready) {
                Text(
                    if (viewModel.tab == "open") "No open bills. Record a bill to track its due date." else "No bills in this view.",
                    color = ChmabaGray400,
                    fontSize = 12.sp,
                    modifier = Modifier.padding(20.dp),
                )
            }
        }
        Spacer(Modifier.height(8.dp))
    }
}

@Composable
private fun SummaryTile(label: String, value: String, detail: String, background: Color, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(14.dp))
            .background(background)
            .padding(horizontal = 10.dp, vertical = 10.dp),
    ) {
        Text(label, color = ChmabaGray500, fontSize = 8.5.sp, fontWeight = FontWeight.Bold, letterSpacing = 0.8.sp)
        Spacer(Modifier.height(3.dp))
        Text(value, color = ChmabaGray900, fontSize = 15.sp, fontWeight = FontWeight.ExtraBold, maxLines = 1)
        Spacer(Modifier.height(2.dp))
        Text(detail, color = ChmabaGray400, fontSize = 9.sp, maxLines = 1)
    }
}

@Composable
private fun BillFormDialog(
    bill: SupplierBillDto?,
    categories: List<ExpenseCategoryDto>,
    saving: Boolean,
    error: String?,
    onDismiss: () -> Unit,
    onSave: (SupplierBillCreateBody) -> Unit,
) {
    val editing = bill != null
    val today = todayIso()
    var vendorName by remember(bill?.id) { mutableStateOf(bill?.vendorName.orEmpty()) }
    var invoiceNumber by remember(bill?.id) { mutableStateOf(bill?.invoiceNumber.orEmpty()) }
    var categoryId by remember(bill?.id) { mutableStateOf(bill?.categoryId?.takeIf { it.isNotBlank() } ?: categories.firstOrNull()?.id.orEmpty()) }
    var issuedOn by remember(bill?.id) { mutableStateOf(bill?.issuedOn ?: today) }
    var dueOn by remember(bill?.id) { mutableStateOf(bill?.dueOn ?: addDays(today, 14)) }
    var amount by remember(bill?.id) { mutableStateOf(bill?.amount ?: "") }
    var taxAmount by remember(bill?.id) { mutableStateOf(bill?.taxAmount?.takeIf { it != "0.00" && it != "0" } ?: "") }
    var notes by remember(bill?.id) { mutableStateOf(bill?.notes.orEmpty()) }
    var localError by remember(bill?.id) { mutableStateOf<String?>(null) }

    val datePattern = Regex("\\d{4}-\\d{2}-\\d{2}")
    val validAmount = amount.trim().toDoubleOrNull()?.let { it > 0 } == true
    val canSave = validAmount && vendorName.isNotBlank() && invoiceNumber.isNotBlank() && categoryId.isNotBlank() &&
        datePattern.matches(issuedOn.trim()) && datePattern.matches(dueOn.trim()) && !saving

    fun submit() {
        if (!canSave) return
        if (dueOn.trim() < issuedOn.trim()) {
            localError = "The due date cannot be before the issue date."
            return
        }
        if ((taxAmount.trim().toDoubleOrNull() ?: 0.0) > (amount.trim().toDoubleOrNull() ?: 0.0)) {
            localError = "Tax cannot be greater than the amount."
            return
        }
        localError = null
        onSave(
            SupplierBillCreateBody(
                vendorName = vendorName.trim(),
                categoryId = categoryId,
                invoiceNumber = invoiceNumber.trim(),
                issuedOn = issuedOn.trim(),
                dueOn = dueOn.trim(),
                amount = amount.trim(),
                taxAmount = taxAmount.trim().ifBlank { "0" },
                notes = notes.trim().takeIf { it.isNotBlank() },
            ),
        )
    }

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = ChmabaSurface,
        title = { Text(if (editing) "Edit bill" else "Record a vendor bill", color = ChmabaGray900, fontSize = 16.sp, fontWeight = FontWeight.ExtraBold) },
        text = {
            Column(modifier = Modifier.verticalScroll(rememberScrollState())) {
                ChmabaTextField(value = vendorName, onValueChange = { vendorName = it }, label = "Vendor", placeholder = "Who the bill is from")
                Spacer(Modifier.height(10.dp))
                ChmabaTextField(value = invoiceNumber, onValueChange = { invoiceNumber = it }, label = "Invoice number", placeholder = "e.g. INV-0042")
                Spacer(Modifier.height(10.dp))
                FieldChips("Category", categories.map { it.id to it.name }, categoryId) { categoryId = it }
                Spacer(Modifier.height(10.dp))
                ChmabaTextField(value = issuedOn, onValueChange = { issuedOn = it }, label = "Issued on", placeholder = "YYYY-MM-DD")
                Spacer(Modifier.height(10.dp))
                ChmabaTextField(value = dueOn, onValueChange = { dueOn = it }, label = "Due on", placeholder = "YYYY-MM-DD")
                Spacer(Modifier.height(10.dp))
                ChmabaTextField(
                    value = amount,
                    onValueChange = { amount = it },
                    label = "Amount",
                    placeholder = "0.00",
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                )
                Spacer(Modifier.height(10.dp))
                ChmabaTextField(
                    value = taxAmount,
                    onValueChange = { taxAmount = it },
                    label = "Tax included",
                    placeholder = "Optional",
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                )
                Spacer(Modifier.height(10.dp))
                ChmabaTextField(value = notes, onValueChange = { notes = it }, label = "Note", placeholder = "Optional")
                if (localError != null || error != null) {
                    Spacer(Modifier.height(10.dp))
                    Text(localError ?: error ?: "", color = ChmabaRed, fontSize = 11.sp, lineHeight = 15.sp)
                }
            }
        },
        confirmButton = {
            ChmabaButton(
                onClick = { submit() },
                text = if (saving) "Saving…" else if (editing) "Save changes" else "Record bill",
                enabled = canSave,
                variant = ButtonVariant.Primary,
                size = ButtonSize.Small,
            )
        },
        dismissButton = {
            ChmabaButton(onClick = onDismiss, text = "Cancel", variant = ButtonVariant.Ghost, size = ButtonSize.Small)
        },
    )
}

@Composable
private fun PayBillDialog(
    bill: SupplierBillDto,
    saving: Boolean,
    error: String?,
    onDismiss: () -> Unit,
    onPay: (SupplierBillPayBody) -> Unit,
) {
    var paidOn by remember(bill.id) { mutableStateOf(todayIso()) }
    var method by remember(bill.id) { mutableStateOf("cash") }
    var reference by remember(bill.id) { mutableStateOf(bill.invoiceNumber) }
    val validDate = Regex("\\d{4}-\\d{2}-\\d{2}").matches(paidOn.trim())
    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = ChmabaSurface,
        title = { Text("Pay bill", color = ChmabaGray900, fontSize = 16.sp, fontWeight = FontWeight.ExtraBold) },
        text = {
            Column(modifier = Modifier.verticalScroll(rememberScrollState())) {
                Text("${bill.vendorName} · ${money(bill.amount, bill.currencyCode)}", color = ChmabaGray900, fontSize = 12.5.sp, fontWeight = FontWeight.Bold)
                Spacer(Modifier.height(2.dp))
                Text("${bill.invoiceNumber} · ${bill.categoryName} · due ${bill.dueOn}", color = ChmabaGray500, fontSize = 10.5.sp)
                Spacer(Modifier.height(10.dp))
                ChmabaTextField(value = paidOn, onValueChange = { paidOn = it }, label = "Paid on", placeholder = "YYYY-MM-DD")
                Spacer(Modifier.height(10.dp))
                FieldChips("Payment method", PAYMENT_METHODS, method) { method = it }
                Spacer(Modifier.height(10.dp))
                ChmabaTextField(value = reference, onValueChange = { reference = it }, label = "Reference", placeholder = "Optional")
                Spacer(Modifier.height(8.dp))
                Text(
                    "This creates one posted expense dated on the bill's issue date, replacing the accrued bill in that period.",
                    color = ChmabaGray500,
                    fontSize = 10.sp,
                    lineHeight = 14.sp,
                )
                if (error != null) {
                    Spacer(Modifier.height(8.dp))
                    Text(error, color = ChmabaRed, fontSize = 11.sp, lineHeight = 15.sp)
                }
            }
        },
        confirmButton = {
            ChmabaButton(
                onClick = { onPay(SupplierBillPayBody(paidOn = paidOn.trim(), paymentMethod = method, reference = reference.trim().takeIf { it.isNotBlank() })) },
                text = if (saving) "Paying…" else "Pay bill",
                enabled = validDate && !saving,
                variant = ButtonVariant.Primary,
                size = ButtonSize.Small,
            )
        },
        dismissButton = {
            ChmabaButton(onClick = onDismiss, text = "Cancel", variant = ButtonVariant.Ghost, size = ButtonSize.Small)
        },
    )
}

@Composable
private fun FieldChips(label: String, options: List<Pair<String, String>>, selected: String, onSelect: (String) -> Unit) {
    Text(label, color = ChmabaGray500, fontSize = 10.5.sp, fontWeight = FontWeight.Bold)
    Spacer(Modifier.height(6.dp))
    Row(modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(7.dp)) {
        options.forEach { (value, text) ->
            val active = value == selected
            Box(
                modifier = Modifier
                    .clip(RoundedCornerShape(9.dp))
                    .background(if (active) ChmabaBlue else ChmabaLavender)
                    .clickable { onSelect(value) }
                    .padding(horizontal = 10.dp, vertical = 6.dp),
            ) {
                Text(text, color = if (active) Color.White else ChmabaBlue, fontSize = 10.5.sp, fontWeight = FontWeight.Bold)
            }
        }
    }
}
