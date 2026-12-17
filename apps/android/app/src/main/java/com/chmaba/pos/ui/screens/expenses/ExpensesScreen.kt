package com.chmaba.pos.ui.screens.expenses

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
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
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.chmaba.pos.data.expenses.ExpenseBudgetReportDto
import com.chmaba.pos.data.expenses.ExpenseBudgetRowDto
import com.chmaba.pos.data.expenses.ExpenseCategoryDto
import com.chmaba.pos.data.expenses.ExpenseCreateBody
import com.chmaba.pos.data.expenses.ExpenseDto
import com.chmaba.pos.data.expenses.ExpenseStatus
import com.chmaba.pos.data.expenses.ExpensesViewModel
import com.chmaba.pos.data.expenses.activeCategories
import com.chmaba.pos.data.expenses.mediaUrl
import com.chmaba.pos.data.reports.ReportPeriod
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
import com.chmaba.pos.ui.theme.ChmabaGray700
import com.chmaba.pos.ui.theme.ChmabaGray900
import com.chmaba.pos.ui.theme.ChmabaLavender
import com.chmaba.pos.ui.theme.ChmabaLimeLight
import com.chmaba.pos.ui.theme.ChmabaRed
import com.chmaba.pos.ui.theme.ChmabaSurface
import java.util.Calendar

private val ExpensesBg = Color(0xFFF7F7FA)
private val RowDivider = Color(0xFFF2F2F5)
private val YellowSoft = Color(0xFFFFF6DF)

private val PAYMENT_METHODS = listOf(
    "cash" to "Cash",
    "khqr" to "KHQR",
    "bank" to "Bank",
    "card" to "Card",
    "other" to "Other",
)

private val RECURRENCES = listOf(
    "none" to "Once",
    "monthly" to "Monthly",
    "quarterly" to "Quarterly",
    "yearly" to "Yearly",
    "weekly" to "Weekly",
)

private val STATUS_FILTERS = listOf(
    "" to "All",
    "posted" to "Posted",
    "pending" to "Waiting",
    "draft" to "Draft",
)

private fun todayIso(): String {
    val calendar = Calendar.getInstance()
    return "%04d-%02d-%02d".format(
        calendar.get(Calendar.YEAR),
        calendar.get(Calendar.MONTH) + 1,
        calendar.get(Calendar.DAY_OF_MONTH),
    )
}

private fun statusTone(status: ExpenseStatus): BadgeTone = when (status) {
    ExpenseStatus.Posted -> BadgeTone.Green
    ExpenseStatus.Pending -> BadgeTone.Yellow
    ExpenseStatus.Draft -> BadgeTone.Neutral
    ExpenseStatus.Rejected -> BadgeTone.Red
    ExpenseStatus.Void -> BadgeTone.Neutral
}

private fun methodLabel(method: String?): String =
    PAYMENT_METHODS.firstOrNull { it.first == method }?.second ?: (method ?: "Cash")

/**
 * The operating-expense ledger, mirroring the web's Expenses view.
 *
 * Amounts are shown in the server's currency, which is the store's own. Drafts and
 * rows waiting for approval never count in profit & loss; each row says where it is.
 */
@Composable
fun ExpensesScreen(
    modifier: Modifier = Modifier,
    viewModel: ExpensesViewModel = androidx.lifecycle.viewmodel.compose.viewModel(),
) {
    val data = (viewModel.state as? LoadState.Ready)?.data
    val expenses = data?.items.orEmpty()
    val summary = data?.summary
    val categories = viewModel.categories.activeCategories()
    val currency = expenses.firstOrNull()?.currencyCode ?: "USD"
    val uriHandler = androidx.compose.ui.platform.LocalUriHandler.current

    var formOpen by remember { mutableStateOf(false) }
    var editing by remember { mutableStateOf<ExpenseDto?>(null) }
    var receiptUrl by remember { mutableStateOf("") }
    var actionsFor by remember { mutableStateOf<ExpenseDto?>(null) }
    var budgetEditing by remember { mutableStateOf(false) }

    if (formOpen) {
        ExpenseFormDialog(
            expense = editing,
            categories = categories,
            receiptUrl = receiptUrl,
            uploadingReceipt = viewModel.uploadingReceipt,
            receiptError = viewModel.receiptError,
            saving = viewModel.saving,
            error = viewModel.saveError,
            onPickReceipt = { name, mime, bytes ->
                viewModel.uploadReceipt(name, mime, bytes) { receiptUrl = it }
            },
            onDismiss = {
                viewModel.clearErrors()
                formOpen = false
                editing = null
                receiptUrl = ""
            },
            onSave = { body ->
                viewModel.save(editing?.id, body) {
                    formOpen = false
                    editing = null
                    receiptUrl = ""
                }
            },
        )
    }

    actionsFor?.let { expense ->
        val status = ExpenseStatus.of(expense.status)
        AlertDialog(
            onDismissRequest = { actionsFor = null },
            containerColor = ChmabaSurface,
            title = {
                Text(expense.categoryName, color = ChmabaGray900, fontSize = 16.sp, fontWeight = FontWeight.ExtraBold)
            },
            text = {
                Column {
                    Text(
                        "${expense.payee ?: "No payee"} · ${expense.spentOn} · ${money(expense.amount, expense.currencyCode)}",
                        color = ChmabaGray500,
                        fontSize = 11.5.sp,
                        lineHeight = 16.sp,
                    )
                    if (!expense.receiptUrl.isNullOrBlank()) {
                        Spacer(Modifier.height(8.dp))
                        Text(
                            "View receipt",
                            color = ChmabaBlue,
                            fontSize = 11.5.sp,
                            fontWeight = FontWeight.Bold,
                            modifier = Modifier
                                .clickable {
                                    mediaUrl(expense.receiptUrl)?.let { url -> runCatching { uriHandler.openUri(url) } }
                                }
                                .padding(vertical = 4.dp),
                        )
                    }
                    Spacer(Modifier.height(12.dp))
                    when (status) {
                        ExpenseStatus.Posted -> ChmabaButton(
                            onClick = {
                                actionsFor = null
                                viewModel.void(expense.id)
                            },
                            text = "Void this expense",
                            variant = ButtonVariant.Danger,
                            size = ButtonSize.Small,
                            modifier = Modifier.fillMaxWidth(),
                        )
                        ExpenseStatus.Draft, ExpenseStatus.Rejected -> {
                            ChmabaButton(
                                onClick = {
                                    actionsFor = null
                                    editing = expense
                                    receiptUrl = expense.receiptUrl.orEmpty()
                                    formOpen = true
                                },
                                text = "Edit",
                                variant = ButtonVariant.Outline,
                                size = ButtonSize.Small,
                                modifier = Modifier.fillMaxWidth(),
                            )
                            Spacer(Modifier.height(8.dp))
                            ChmabaButton(
                                onClick = {
                                    actionsFor = null
                                    viewModel.submit(expense.id)
                                },
                                text = "Post now",
                                variant = ButtonVariant.Primary,
                                size = ButtonSize.Small,
                                modifier = Modifier.fillMaxWidth(),
                            )
                            Spacer(Modifier.height(8.dp))
                            ChmabaButton(
                                onClick = {
                                    actionsFor = null
                                    viewModel.delete(expense.id)
                                },
                                text = "Delete draft",
                                variant = ButtonVariant.Danger,
                                size = ButtonSize.Small,
                                modifier = Modifier.fillMaxWidth(),
                            )
                        }
                        ExpenseStatus.Pending -> ChmabaButton(
                            onClick = {
                                actionsFor = null
                                editing = expense
                                receiptUrl = expense.receiptUrl.orEmpty()
                                formOpen = true
                            },
                            text = "Edit (withdraws approval)",
                            variant = ButtonVariant.Outline,
                            size = ButtonSize.Small,
                            modifier = Modifier.fillMaxWidth(),
                        )
                        ExpenseStatus.Void -> Text("This expense was voided.", color = ChmabaGray500, fontSize = 11.5.sp)
                    }
                }
            },
            confirmButton = {
                ChmabaButton(
                    onClick = { actionsFor = null },
                    text = "Close",
                    variant = ButtonVariant.Ghost,
                    size = ButtonSize.Small,
                )
            },
        )
    }

    if (budgetEditing) {
        val currentBudget = viewModel.budget
        if (currentBudget != null && viewModel.period == ReportPeriod.ThisMonth) {
            val month = viewModel.period.from.take(7)
            BudgetEditDialog(
                month = month,
                rows = currentBudget.rows,
                currency = currentBudget.currencyCode,
                saving = viewModel.saving,
                error = viewModel.saveError,
                onDismiss = {
                    viewModel.clearErrors()
                    budgetEditing = false
                },
                onSave = { values ->
                    viewModel.saveBudget(month, values) { budgetEditing = false }
                },
            )
        }
    }

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(ExpensesBg)
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(
                    "Expenses",
                    color = ChmabaGray900,
                    fontSize = 20.sp,
                    fontWeight = FontWeight.ExtraBold,
                    letterSpacing = (-0.05).sp,
                )
                Spacer(Modifier.height(2.dp))
                Text("Rent, wages and every other cost.", color = ChmabaGray500, fontSize = 12.5.sp)
            }
            ChmabaButton(
                onClick = {
                    editing = null
                    receiptUrl = ""
                    viewModel.clearErrors()
                    formOpen = true
                },
                text = "Record",
                variant = ButtonVariant.Primary,
                size = ButtonSize.Small,
                enabled = categories.isNotEmpty(),
                leadingIcon = {
                    Icon(ChmabaIcons.Plus, contentDescription = null, tint = Color.White, modifier = Modifier.size(14.dp))
                },
            )
        }

        Spacer(Modifier.height(14.dp))

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            ReportPeriod.entries.forEach { entry ->
                val active = entry == viewModel.period
                Box(
                    modifier = Modifier
                        .clip(RoundedCornerShape(9.dp))
                        .background(if (active) ChmabaBlue else ChmabaSurface)
                        .clickable { viewModel.select(entry) }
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

        Spacer(Modifier.height(12.dp))

        Row(
            modifier = Modifier
                .fillMaxWidth()
                .horizontalScroll(rememberScrollState()),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            STATUS_FILTERS.forEach { (value, label) ->
                val active = (viewModel.status ?: "") == value
                Box(
                    modifier = Modifier
                        .clip(RoundedCornerShape(9.dp))
                        .background(if (active) ChmabaLavender else ChmabaSurface)
                        .clickable { viewModel.selectStatus(value.takeIf { it.isNotBlank() }) }
                        .padding(horizontal = 12.dp, vertical = 6.dp),
                ) {
                    Text(
                        label,
                        color = if (active) ChmabaBlue else ChmabaGray500,
                        fontSize = 10.5.sp,
                        fontWeight = FontWeight.Bold,
                    )
                }
            }
        }

        Spacer(Modifier.height(12.dp))

        Row(horizontalArrangement = Arrangement.spacedBy(9.dp)) {
            SummaryTile(
                label = "POSTED",
                value = money(summary?.postedTotal ?: "0.00", currency),
                detail = "${summary?.postedCount ?: 0} counted",
                background = ChmabaLavender,
                modifier = Modifier.weight(1f),
            )
            SummaryTile(
                label = "WAITING",
                value = money(summary?.pendingTotal ?: "0.00", currency),
                detail = "${summary?.pendingCount ?: 0} for approval",
                background = YellowSoft,
                modifier = Modifier.weight(1f),
            )
            SummaryTile(
                label = "DRAFTS",
                value = money(summary?.draftTotal ?: "0.00", currency),
                detail = "${summary?.draftCount ?: 0} unfinished",
                background = ChmabaLimeLight,
                modifier = Modifier.weight(1f),
            )
        }

        Spacer(Modifier.height(12.dp))

        val budget = viewModel.budget
        if (viewModel.period == ReportPeriod.ThisMonth && budget != null) {
            if ((budget.totalBudget.toDoubleOrNull() ?: 0.0) > 0.0) {
                BudgetCard(budget, onEdit = {
                    viewModel.clearErrors()
                    budgetEditing = true
                })
            } else {
                SetBudgetCard(onClick = {
                    viewModel.clearErrors()
                    budgetEditing = true
                })
            }
            Spacer(Modifier.height(12.dp))
        }

        if (viewModel.actionError != null) {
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
            expenses.forEachIndexed { index, expense ->
                if (index > 0) {
                    Box(Modifier.fillMaxWidth().height(1.dp).background(RowDivider))
                }
                val status = ExpenseStatus.of(expense.status)
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .clickable { actionsFor = expense }
                        .padding(horizontal = 16.dp, vertical = 12.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(Modifier.weight(1f)) {
                        Text(
                            expense.categoryName,
                            color = ChmabaGray900,
                            fontSize = 12.5.sp,
                            fontWeight = FontWeight.Bold,
                        )
                        Spacer(Modifier.height(2.dp))
                        Text(
                            listOfNotNull(
                                expense.payee?.takeIf { it.isNotBlank() },
                                expense.spentOn,
                                expense.storeName ?: "Company-wide",
                            ).joinToString(" · "),
                            color = ChmabaGray400,
                            fontSize = 10.sp,
                        )
                        Spacer(Modifier.height(2.dp))
                        Text(
                            listOfNotNull(
                                methodLabel(expense.paymentMethod),
                                "repeats".takeIf { expense.recurrence != "none" },
                                "receipt attached".takeIf { !expense.receiptUrl.isNullOrBlank() },
                            ).joinToString(" · "),
                            color = ChmabaGray400,
                            fontSize = 10.sp,
                        )
                    }
                    Spacer(Modifier.width(10.dp))
                    Column(horizontalAlignment = Alignment.End) {
                        Text(
                            money(expense.amount, expense.currencyCode),
                            color = ChmabaGray900,
                            fontSize = 12.5.sp,
                            fontWeight = FontWeight.ExtraBold,
                        )
                        Spacer(Modifier.height(4.dp))
                        ChmabaBadge(expense.statusLabel(status), statusTone(status))
                    }
                }
            }
            LoadStateNotice(
                state = viewModel.state,
                loadingMessage = "Loading expenses…",
                failedTitle = "Could not load expenses",
                onRetry = { viewModel.load() },
            )
            if (expenses.isEmpty() && viewModel.state is LoadState.Ready) {
                Text(
                    "No expenses in this period. Record the first one above.",
                    color = ChmabaGray400,
                    fontSize = 12.sp,
                    modifier = Modifier.padding(20.dp),
                )
            }
        }
        Spacer(Modifier.height(8.dp))
    }
}

private fun ExpenseDto.statusLabel(status: ExpenseStatus): String = when (status) {
    ExpenseStatus.Pending -> "Waiting"
    else -> status.label
}

@Composable
private fun SummaryTile(
    label: String,
    value: String,
    detail: String,
    background: Color,
    modifier: Modifier = Modifier,
) {
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(14.dp))
            .background(background)
            .padding(horizontal = 10.dp, vertical = 10.dp),
    ) {
        Text(label, color = ChmabaGray500, fontSize = 8.5.sp, fontWeight = FontWeight.Bold, letterSpacing = 0.8.sp)
        Spacer(Modifier.height(3.dp))
        Text(
            value,
            color = ChmabaGray900,
            fontSize = 15.sp,
            fontWeight = FontWeight.ExtraBold,
            maxLines = 1,
        )
        Spacer(Modifier.height(2.dp))
        Text(detail, color = ChmabaGray400, fontSize = 9.sp, maxLines = 1)
    }
}

@Composable
private fun BudgetCard(budget: ExpenseBudgetReportDto, onEdit: () -> Unit) {
    val total = budget.totalBudget.toDoubleOrNull() ?: 0.0
    val spent = budget.totalActual.toDoubleOrNull() ?: 0.0
    val over = spent > total
    val percent = if (total > 0) (spent / total * 100).coerceIn(0.0, 100.0) else 0.0
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(ChmabaSurface)
            .padding(16.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text("Budget vs actual", color = ChmabaGray900, fontSize = 13.sp, fontWeight = FontWeight.ExtraBold)
                Spacer(Modifier.height(2.dp))
                Text("This month, posted expenses only", color = ChmabaGray400, fontSize = 10.sp)
            }
            ChmabaBadge(if (over) "Over" else "On track", if (over) BadgeTone.Red else BadgeTone.Green)
            Spacer(Modifier.width(8.dp))
            ChmabaButton(
                onClick = onEdit,
                text = "Edit",
                variant = ButtonVariant.Soft,
                size = ButtonSize.Small,
            )
        }
        Spacer(Modifier.height(10.dp))
        Text(
            "${money(spent, budget.currencyCode)} of ${money(total, budget.currencyCode)}",
            color = ChmabaGray900,
            fontSize = 12.sp,
            fontWeight = FontWeight.Bold,
        )
        Spacer(Modifier.height(6.dp))
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .height(6.dp)
                .clip(RoundedCornerShape(99.dp))
                .background(Color(0xFFF0F0F4)),
        ) {
            Box(
                modifier = Modifier
                    .fillMaxWidth(percent.toFloat() / 100f)
                    .fillMaxHeight()
                    .clip(RoundedCornerShape(99.dp))
                    .background(if (over) Color(0xFFDC6B60) else ChmabaBlue),
            )
        }
        val rows = budget.rows.filter { (it.amount.toDoubleOrNull() ?: 0.0) > 0.0 }.take(3)
        if (rows.isNotEmpty()) {
            Spacer(Modifier.height(10.dp))
            rows.forEach { row ->
                Row(
                    modifier = Modifier.fillMaxWidth().padding(vertical = 3.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(row.categoryName, color = ChmabaGray700, fontSize = 11.sp, modifier = Modifier.weight(1f), maxLines = 1)
                    Text(
                        "${money(row.actual, budget.currencyCode)} / ${money(row.amount, budget.currencyCode)}",
                        color = if (row.overBudget) Color(0xFFC2564B) else ChmabaGray900,
                        fontSize = 10.5.sp,
                        fontWeight = FontWeight.Bold,
                    )
                }
            }
        }
    }
}

@Composable
private fun SetBudgetCard(onClick: () -> Unit) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(ChmabaSurface)
            .padding(16.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(Modifier.weight(1f)) {
            Text("No budget for this month", color = ChmabaGray900, fontSize = 12.sp, fontWeight = FontWeight.ExtraBold)
            Spacer(Modifier.height(2.dp))
            Text("Set a limit per category to spot overspending early.", color = ChmabaGray400, fontSize = 10.sp)
        }
        Spacer(Modifier.width(8.dp))
        ChmabaButton(
            onClick = onClick,
            text = "Set budget",
            variant = ButtonVariant.Soft,
            size = ButtonSize.Small,
        )
    }
}

@Composable
private fun BudgetEditDialog(
    month: String,
    rows: List<ExpenseBudgetRowDto>,
    currency: String,
    saving: Boolean,
    error: String?,
    onDismiss: () -> Unit,
    onSave: (Map<String, String>) -> Unit,
) {
    var values by remember(rows) {
        mutableStateOf(
            rows.associate { row ->
                row.categoryId to if ((row.amount.toDoubleOrNull() ?: 0.0) > 0.0) row.amount else ""
            },
        )
    }
    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = ChmabaSurface,
        title = { Text("Budget for $month", color = ChmabaGray900, fontSize = 16.sp, fontWeight = FontWeight.ExtraBold) },
        text = {
            Column(modifier = Modifier.verticalScroll(rememberScrollState())) {
                Text("Set a monthly limit per category. Blank or zero means no limit.", color = ChmabaGray400, fontSize = 10.sp)
                Spacer(Modifier.height(10.dp))
                rows.forEach { row ->
                    Row(
                        modifier = Modifier.fillMaxWidth().padding(vertical = 4.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(Modifier.weight(1f)) {
                            Text(
                                row.categoryName,
                                color = if (row.isActive) ChmabaGray900 else ChmabaGray400,
                                fontSize = 11.5.sp,
                                fontWeight = FontWeight.Bold,
                                maxLines = 1,
                            )
                            Text("Spent ${money(row.actual, currency)}", color = ChmabaGray400, fontSize = 9.5.sp)
                        }
                        Spacer(Modifier.width(8.dp))
                        BasicTextField(
                            value = values[row.categoryId].orEmpty(),
                            onValueChange = { next -> values = values + (row.categoryId to next) },
                            singleLine = true,
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                            textStyle = TextStyle(color = ChmabaGray900, fontSize = 12.sp, fontWeight = FontWeight.Bold, textAlign = TextAlign.End),
                            modifier = Modifier
                                .width(98.dp)
                                .clip(RoundedCornerShape(9.dp))
                                .background(Color(0xFFF7F7FA))
                                .padding(horizontal = 9.dp, vertical = 8.dp),
                        )
                    }
                }
                if (error != null) {
                    Spacer(Modifier.height(8.dp))
                    Text(error, color = ChmabaRed, fontSize = 11.sp, lineHeight = 15.sp)
                }
            }
        },
        confirmButton = {
            ChmabaButton(
                onClick = { onSave(values) },
                text = if (saving) "Saving…" else "Save budget",
                enabled = !saving,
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
private fun ExpenseFormDialog(
    expense: ExpenseDto?,
    categories: List<ExpenseCategoryDto>,
    receiptUrl: String,
    uploadingReceipt: Boolean,
    receiptError: String?,
    saving: Boolean,
    error: String?,
    onPickReceipt: (String, String, ByteArray) -> Unit,
    onDismiss: () -> Unit,
    onSave: (ExpenseCreateBody) -> Unit,
) {
    val editing = expense != null
    val pending = expense?.status == "pending"
    var spentOn by remember(expense?.id) { mutableStateOf(expense?.spentOn ?: todayIso()) }
    var amount by remember(expense?.id) { mutableStateOf(expense?.amount ?: "") }
    var taxAmount by remember(expense?.id) { mutableStateOf(expense?.taxAmount?.takeIf { it != "0.00" && it != "0" } ?: "") }
    var categoryId by remember(expense?.id) {
        mutableStateOf(expense?.categoryId?.takeIf { it.isNotBlank() } ?: categories.firstOrNull()?.id.orEmpty())
    }
    var payee by remember(expense?.id) { mutableStateOf(expense?.payee.orEmpty()) }
    var paymentMethod by remember(expense?.id) { mutableStateOf(expense?.paymentMethod ?: "cash") }
    var reference by remember(expense?.id) { mutableStateOf(expense?.reference.orEmpty()) }
    var note by remember(expense?.id) { mutableStateOf(expense?.note.orEmpty()) }
    var recurrence by remember(expense?.id) { mutableStateOf(expense?.recurrence ?: "none") }
    var recurrenceEndOn by remember(expense?.id) { mutableStateOf(expense?.recurrenceEndOn.orEmpty()) }
    var pickReceiptError by remember(expense?.id) { mutableStateOf<String?>(null) }

    val receiptContext = androidx.compose.ui.platform.LocalContext.current
    val uriHandler = androidx.compose.ui.platform.LocalUriHandler.current
    val pickReceipt = androidx.activity.compose.rememberLauncherForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.GetContent(),
    ) { uri ->
        if (uri != null) {
            val bytes = readReceiptJpeg(receiptContext, uri)
            if (bytes == null) {
                pickReceiptError = "Could not read that photo."
            } else {
                pickReceiptError = null
                onPickReceipt("receipt-${System.currentTimeMillis()}.jpg", "image/jpeg", bytes)
            }
        }
    }

    val validAmount = amount.trim().toDoubleOrNull()?.let { it > 0 } == true
    val validDate = Regex("\\d{4}-\\d{2}-\\d{2}").matches(spentOn.trim())
    val canSave = validAmount && validDate && categoryId.isNotBlank() && !saving && !uploadingReceipt

    fun body(submit: Boolean) = ExpenseCreateBody(
        spentOn = spentOn.trim(),
        amount = amount.trim(),
        categoryId = categoryId,
        taxAmount = taxAmount.trim().ifBlank { "0" },
        payee = payee.trim().takeIf { it.isNotBlank() },
        paymentMethod = paymentMethod,
        reference = reference.trim().takeIf { it.isNotBlank() },
        note = note.trim().takeIf { it.isNotBlank() },
        receiptUrl = receiptUrl.trim().takeIf { it.isNotBlank() },
        recurrence = recurrence,
        recurrenceEndOn = recurrenceEndOn.trim().takeIf { it.isNotBlank() && recurrence != "none" },
        submit = submit,
    )

    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = ChmabaSurface,
        title = {
            Text(
                if (editing) "Edit expense" else "Record an expense",
                color = ChmabaGray900,
                fontSize = 16.sp,
                fontWeight = FontWeight.ExtraBold,
            )
        },
        text = {
            Column(modifier = Modifier.verticalScroll(rememberScrollState())) {
                ChmabaTextField(
                    value = spentOn,
                    onValueChange = { spentOn = it },
                    label = "Date",
                    placeholder = "YYYY-MM-DD",
                )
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
                    value = payee,
                    onValueChange = { payee = it },
                    label = "Paid to",
                    placeholder = "Optional",
                )
                Spacer(Modifier.height(10.dp))
                ChmabaTextField(
                    value = note,
                    onValueChange = { note = it },
                    label = "Note",
                    placeholder = "Optional",
                )
                Spacer(Modifier.height(10.dp))
                ChmabaTextField(
                    value = reference,
                    onValueChange = { reference = it },
                    label = "Reference",
                    placeholder = "Optional",
                )
                Spacer(Modifier.height(10.dp))
                ChmabaTextField(
                    value = taxAmount,
                    onValueChange = { taxAmount = it },
                    label = "Tax included",
                    placeholder = "Optional",
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                )

                Spacer(Modifier.height(12.dp))
                FieldChips("Category", categories.map { it.id to it.name }, categoryId) { categoryId = it }
                Spacer(Modifier.height(12.dp))
                FieldChips("Payment method", PAYMENT_METHODS, paymentMethod) { paymentMethod = it }
                Spacer(Modifier.height(12.dp))
                FieldChips("Repeat", RECURRENCES, recurrence) { recurrence = it }
                if (recurrence != "none") {
                    Spacer(Modifier.height(10.dp))
                    ChmabaTextField(
                        value = recurrenceEndOn,
                        onValueChange = { recurrenceEndOn = it },
                        label = "Repeat until",
                        placeholder = "YYYY-MM-DD (optional)",
                    )
                    Spacer(Modifier.height(4.dp))
                    Text(
                        "The next bill posts itself on its date.",
                        color = ChmabaGray400,
                        fontSize = 10.sp,
                    )
                }
                Spacer(Modifier.height(12.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Column(Modifier.weight(1f)) {
                        Text("Receipt", color = ChmabaGray900, fontSize = 12.sp, fontWeight = FontWeight.Bold)
                        Spacer(Modifier.height(1.dp))
                        Text(
                            if (receiptUrl.isNotBlank()) "Attached. Upload another to replace it." else "Optional photo of the bill, kept with the record.",
                            color = ChmabaGray400,
                            fontSize = 10.sp,
                            lineHeight = 14.sp,
                        )
                    }
                    if (receiptUrl.isNotBlank()) {
                        Text(
                            "View",
                            color = ChmabaBlue,
                            fontSize = 11.sp,
                            fontWeight = FontWeight.Bold,
                            modifier = Modifier
                                .clickable {
                                    mediaUrl(receiptUrl)?.let { url -> runCatching { uriHandler.openUri(url) } }
                                }
                                .padding(horizontal = 6.dp, vertical = 4.dp),
                        )
                    }
                    ChmabaButton(
                        onClick = {
                            pickReceiptError = null
                            pickReceipt.launch("image/*")
                        },
                        text = when {
                            uploadingReceipt -> "Uploading…"
                            receiptUrl.isNotBlank() -> "Replace"
                            else -> "Upload"
                        },
                        enabled = !uploadingReceipt && !saving,
                        variant = ButtonVariant.Outline,
                        size = ButtonSize.Small,
                    )
                }
                val shownReceiptError = pickReceiptError ?: receiptError
                if (!shownReceiptError.isNullOrBlank()) {
                    Spacer(Modifier.height(4.dp))
                    Text(shownReceiptError, color = ChmabaRed, fontSize = 10.5.sp)
                }
                if (error != null) {
                    Spacer(Modifier.height(10.dp))
                    Text(error, color = ChmabaRed, fontSize = 11.sp, lineHeight = 15.sp)
                }
            }
        },
        confirmButton = {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (!pending) {
                    ChmabaButton(
                        onClick = { onSave(body(false)) },
                        text = if (saving) "Saving…" else "Save draft",
                        enabled = canSave,
                        variant = ButtonVariant.Outline,
                        size = ButtonSize.Small,
                    )
                }
                ChmabaButton(
                    onClick = { onSave(body(!pending)) },
                    text = if (saving) "Saving…" else if (pending) "Save changes" else if (editing) "Save & post" else "Record",
                    enabled = canSave,
                    variant = ButtonVariant.Primary,
                    size = ButtonSize.Small,
                )
            }
        },
        dismissButton = {
            ChmabaButton(
                onClick = onDismiss,
                text = "Cancel",
                variant = ButtonVariant.Ghost,
                size = ButtonSize.Small,
            )
        },
    )
}

/**
 * Reads a picked receipt photo, scales it to at most 1600px on its longer side and
 * compresses it to JPEG so it fits the media route's 5 MB cap. Returns null when
 * the content cannot be decoded as an image.
 */
private fun readReceiptJpeg(context: android.content.Context, uri: android.net.Uri): ByteArray? {
    val raw = try {
        context.contentResolver.openInputStream(uri)?.use { stream -> stream.readBytes() }
    } catch (_: Exception) {
        null
    } ?: return null
    val bitmap = android.graphics.BitmapFactory.decodeByteArray(raw, 0, raw.size) ?: return null
    val maxSide = 1600f
    val scale = minOf(1f, maxSide / maxOf(bitmap.width, bitmap.height).coerceAtLeast(1).toFloat())
    val scaled = if (scale < 1f) {
        android.graphics.Bitmap.createScaledBitmap(
            bitmap,
            (bitmap.width * scale).toInt().coerceAtLeast(1),
            (bitmap.height * scale).toInt().coerceAtLeast(1),
            true,
        )
    } else {
        bitmap
    }
    val out = java.io.ByteArrayOutputStream()
    val ok = scaled.compress(android.graphics.Bitmap.CompressFormat.JPEG, 80, out)
    if (scaled !== bitmap) scaled.recycle()
    bitmap.recycle()
    if (!ok) return null
    return out.toByteArray().takeIf { it.size in 1..5_000_000 }
}

@Composable
private fun FieldChips(
    label: String,
    options: List<Pair<String, String>>,
    selected: String,
    onSelect: (String) -> Unit,
) {
    Text(label, color = ChmabaGray500, fontSize = 10.5.sp, fontWeight = FontWeight.Bold)
    Spacer(Modifier.height(6.dp))
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .horizontalScroll(rememberScrollState()),
        horizontalArrangement = Arrangement.spacedBy(7.dp),
    ) {
        options.forEach { (value, text) ->
            val active = value == selected
            Box(
                modifier = Modifier
                    .clip(RoundedCornerShape(9.dp))
                    .background(if (active) ChmabaBlue else ChmabaLavender)
                    .clickable { onSelect(value) }
                    .padding(horizontal = 10.dp, vertical = 6.dp),
            ) {
                Text(
                    text,
                    color = if (active) Color.White else ChmabaBlue,
                    fontSize = 10.5.sp,
                    fontWeight = FontWeight.Bold,
                )
            }
        }
    }
}
