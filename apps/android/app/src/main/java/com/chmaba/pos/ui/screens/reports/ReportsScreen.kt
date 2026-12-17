package com.chmaba.pos.ui.screens.reports

import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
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
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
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
import com.chmaba.pos.data.expenses.CashFlowReportDto
import com.chmaba.pos.data.expenses.ConsolidatedCashFlowDto
import com.chmaba.pos.data.expenses.ConsolidatedProfitLossDto
import com.chmaba.pos.data.expenses.ProfitLossDto
import com.chmaba.pos.data.reports.MixShare
import com.chmaba.pos.data.reports.ReportPeriod
import com.chmaba.pos.data.reports.ReportSummaryDto
import com.chmaba.pos.data.reports.salesMix
import com.chmaba.pos.data.store.LoadState
import com.chmaba.pos.data.store.money
import com.chmaba.pos.ui.components.BadgeTone
import com.chmaba.pos.ui.components.ButtonSize
import com.chmaba.pos.ui.components.ButtonVariant
import com.chmaba.pos.ui.components.ChmabaBadge
import com.chmaba.pos.ui.components.ChmabaButton
import com.chmaba.pos.ui.icons.ChmabaIcons
import com.chmaba.pos.ui.theme.ChmabaBlue
import com.chmaba.pos.ui.theme.ChmabaGray400
import com.chmaba.pos.ui.theme.ChmabaGray500
import com.chmaba.pos.ui.theme.ChmabaGray700
import com.chmaba.pos.ui.theme.ChmabaGray900
import com.chmaba.pos.ui.theme.ChmabaGreen
import com.chmaba.pos.ui.theme.ChmabaLavender
import com.chmaba.pos.ui.theme.ChmabaLimeLight
import com.chmaba.pos.ui.theme.ChmabaPeach
import com.chmaba.pos.ui.theme.ChmabaSurface

private val ReportsBg = Color(0xFFF7F7FA)
private val YellowSoft = Color(0xFFFFF6DF)
private val BarIdle = Color(0xFFDCD9FB)
private val TrackBg = Color(0xFFF0F0F4)

/** Share-bar colours, cycled in the order the server ranks the rows. */
private val ShareColors = listOf(ChmabaBlue, Color(0xFFC4F27C), ChmabaPeach, Color(0xFFB9B2FA), ChmabaGray400)

private data class Metric(
    val label: String,
    val value: String,
    val detail: String,
    val background: Color,
)

/**
 * Sales reporting, driven by `GET /reports/summary` (the endpoint the web's
 * reports view uses). The period chips refetch through the shared view model.
 */
@Composable
fun ReportsScreen(
    modifier: Modifier = Modifier,
    state: LoadState<ReportSummaryDto> = LoadState.Loading,
    period: ReportPeriod = ReportPeriod.Today,
    onSelectPeriod: (ReportPeriod) -> Unit = {},
    onRetry: () -> Unit = {},
    onExport: () -> Unit = {},
    /** True while the export is being fetched, so the button can hold. */
    exporting: Boolean = false,
    /** The API's refusal or failure for the last export. */
    exportError: String? = null,
    /** Whether this workspace's plan includes the server's invoice export. */
    planAllowsExport: Boolean = true,
    /** The profit-and-loss statement for the same window, when the plan and role allow it. */
    profitLoss: ProfitLossDto? = null,
    /** The cash statement for the same window. */
    cashFlow: CashFlowReportDto? = null,
    /** Profit and loss across every store, when the plan and role allow it. */
    consolidatedProfitLoss: ConsolidatedProfitLossDto? = null,
    /** Cash flow across every store, when the plan and role allow it. */
    consolidatedCashFlow: ConsolidatedCashFlowDto? = null,
) {
    val summary = (state as? LoadState.Ready)?.data

    Column(
        modifier = modifier
            .fillMaxSize()
            .background(ReportsBg)
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(
                    "Reports",
                    color = ChmabaGray900,
                    fontSize = 20.sp,
                    fontWeight = FontWeight.ExtraBold,
                    letterSpacing = (-0.05).sp,
                )
                Spacer(Modifier.height(2.dp))
                Text(
                    summary?.let { "${it.fromDate} – ${it.toDate}" } ?: "Sales for the selected period.",
                    color = ChmabaGray500,
                    fontSize = 12.5.sp,
                )
            }
            Box(
                modifier = Modifier
                    .size(34.dp)
                    .clip(RoundedCornerShape(10.dp))
                    .background(ChmabaSurface)
                    .clickable(enabled = planAllowsExport && !exporting, onClick = onExport),
                contentAlignment = Alignment.Center,
            ) {
                Icon(
                    ChmabaIcons.Download,
                    contentDescription = "Export",
                    tint = ChmabaGray500,
                    modifier = Modifier.size(17.dp),
                )
            }
        }

        if (!planAllowsExport) {
            Spacer(Modifier.height(10.dp))
            Text(
                "Exporting invoices needs a plan that includes advanced reports.",
                color = ChmabaGray500,
                fontSize = 11.sp,
                lineHeight = 15.sp,
            )
        }
        if (exportError != null) {
            Spacer(Modifier.height(8.dp))
            Text(
                exportError,
                color = Color(0xFFC2564B),
                fontSize = 11.sp,
                lineHeight = 15.sp,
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
                val active = entry == period
                Box(
                    modifier = Modifier
                        .clip(RoundedCornerShape(9.dp))
                        .background(if (active) ChmabaBlue else ChmabaSurface)
                        .clickable { onSelectPeriod(entry) }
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

        if (state is LoadState.Loading) {
            Notice("Loading the report…")
            return@Column
        }
        if (state is LoadState.Failed) {
            Failed(state.message, onRetry)
            return@Column
        }
        if (summary == null) {
            Notice("No report data in this period.")
            return@Column
        }

        val currency = summary.currency
        val metrics = listOf(
            Metric("Net sales", money(summary.effectiveNetRaw, currency), "After discounts & refunds", ChmabaLavender),
            Metric(
                "Transactions",
                summary.transactions.toString(),
                "${"%.1f".format(summary.averagePerDay)} avg/day",
                ChmabaLimeLight,
            ),
            Metric("Average order", money(summary.averageOrder, currency), "Net per paid order", ChmabaPeach),
            Metric(
                "Refunds",
                money(summary.refunds, currency),
                if (summary.refundsCount == 1) "1 order" else "${summary.refundsCount} orders",
                YellowSoft,
            ),
        )

        Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                MetricCard(metrics[0], Modifier.weight(1f))
                MetricCard(metrics[1], Modifier.weight(1f))
            }
            Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                MetricCard(metrics[2], Modifier.weight(1f))
                MetricCard(metrics[3], Modifier.weight(1f))
            }
        }

        Spacer(Modifier.height(12.dp))

        if (profitLoss != null) {
            ProfitLossCard(profitLoss, currency)
            Spacer(Modifier.height(12.dp))
        }

        if (cashFlow != null) {
            CashFlowCard(cashFlow, currency)
            Spacer(Modifier.height(12.dp))
        }

        if (consolidatedProfitLoss != null) {
            ConsolidatedProfitLossCard(consolidatedProfitLoss)
            Spacer(Modifier.height(12.dp))
        }

        if (consolidatedCashFlow != null) {
            ConsolidatedCashFlowCard(consolidatedCashFlow)
            Spacer(Modifier.height(12.dp))
        }

        // Sales by day. The API returns one row per local day that had a paid
        // order, so days with no trade are absent rather than zero.
        val days = summary.dailySales.takeLast(8)
        val peak = days.maxOfOrNull { it.value } ?: 0.0
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(16.dp))
                .background(ChmabaSurface)
                .padding(16.dp),
        ) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text("Sales by day", color = ChmabaGray900, fontSize = 13.sp, fontWeight = FontWeight.ExtraBold)
                    Spacer(Modifier.height(2.dp))
                    Text(
                        "${summary.fromDate} – ${summary.toDate}",
                        color = ChmabaGray400,
                        fontSize = 10.sp,
                    )
                }
                ChmabaBadge(
                    if (days.size == 1) "1 day" else "${days.size} days",
                    BadgeTone.Neutral,
                )
            }
            Spacer(Modifier.height(14.dp))
            if (days.isEmpty() || peak <= 0.0) {
                Text("No paid sales in this period.", color = ChmabaGray400, fontSize = 11.5.sp)
            } else {
                AnimatedBars(days.map { (it.value / peak).toFloat().coerceIn(0.04f, 1f) })
            }
        }

        Spacer(Modifier.height(12.dp))

        val payments = salesMix(summary.paymentMethods)
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(16.dp))
                .background(ChmabaSurface)
                .padding(16.dp),
        ) {
            Text("Payment breakdown", color = ChmabaGray900, fontSize = 13.sp, fontWeight = FontWeight.ExtraBold)
            Spacer(Modifier.height(14.dp))
            if (payments.isEmpty()) {
                Text("No payments recorded in this period.", color = ChmabaGray400, fontSize = 11.5.sp)
            } else {
                payments.forEachIndexed { index, share ->
                    if (index > 0) Spacer(Modifier.height(12.dp))
                    ShareBar(share.label, share.percent, ShareColors[index % ShareColors.size])
                }
            }
        }

        Spacer(Modifier.height(12.dp))

        val categories = salesMix(summary.categorySales)
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(16.dp))
                .background(ChmabaSurface)
                .padding(16.dp),
        ) {
            Text("Top categories", color = ChmabaGray900, fontSize = 13.sp, fontWeight = FontWeight.ExtraBold)
            Spacer(Modifier.height(14.dp))
            if (categories.isEmpty()) {
                Text("No category sales in this period.", color = ChmabaGray400, fontSize = 11.5.sp)
            } else {
                categories.forEachIndexed { index, share ->
                    if (index > 0) Spacer(Modifier.height(12.dp))
                    CategoryRow(share, money(share.amount, currency), ShareColors[index % ShareColors.size])
                }
            }
        }

        Spacer(Modifier.height(8.dp))
    }
}

@Composable
private fun ProfitLossCard(report: ProfitLossDto, currency: String) {
    val net = report.netProfit.toDoubleOrNull() ?: 0.0
    val lines = buildList {
        add(Triple("Revenue", money(report.netRevenue, currency), "Net of refunds"))
        add(Triple("Cost of goods", "-" + money(report.costOfGoods, currency), "Cost of sold units"))
        add(Triple("Gross profit", money(report.grossProfit, currency), "${"%.1f".format(report.grossMarginPercent)}% margin"))
        add(Triple("Warranty claims", "-" + money(report.warrantyClaims, currency), "Resolved repairs and replacements"))
        if ((report.warrantySupplierCredits.toDoubleOrNull() ?: 0.0) > 0.0) {
            add(Triple("Supplier credits", "+" + money(report.warrantySupplierCredits, currency), "Reimbursed warranty work"))
        }
        add(Triple("Stock written off", "-" + money(report.writeOffs, currency), "Scrapped or written-down stock"))
        add(Triple("Contribution", money(report.contributionProfit, currency), "${"%.1f".format(report.contributionMarginPercent)}% of revenue"))
        add(Triple("Expenses", "-" + money(report.expensesTotal, currency), "${report.expenseCount} posted"))
        add(Triple("Unpaid bills", "-" + money(report.accruedBills, currency), "${report.accruedBillCount} accrued"))
        add(Triple("Net profit", money(report.netProfit, currency), "${"%.1f".format(report.netMarginPercent)}% of revenue"))
    }
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(ChmabaSurface)
            .padding(16.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text("Profit & loss", color = ChmabaGray900, fontSize = 13.sp, fontWeight = FontWeight.ExtraBold)
                Spacer(Modifier.height(2.dp))
                Text(
                    "${report.fromDate} – ${report.toDate}",
                    color = ChmabaGray400,
                    fontSize = 10.sp,
                )
            }
            ChmabaBadge(
                if (net >= 0) "Profit" else "Loss",
                if (net >= 0) BadgeTone.Green else BadgeTone.Red,
            )
        }
        Spacer(Modifier.height(12.dp))
        lines.forEach { (label, value, detail) ->
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(vertical = 5.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(Modifier.weight(1f)) {
                    Text(label, color = ChmabaGray900, fontSize = 12.sp, fontWeight = FontWeight.Bold)
                    Text(detail, color = ChmabaGray400, fontSize = 9.5.sp)
                }
                Text(
                    value,
                    color = if (label == "Net profit" && net < 0) Color(0xFFC2564B) else ChmabaGray900,
                    fontSize = 12.5.sp,
                    fontWeight = FontWeight.ExtraBold,
                )
            }
        }
        val categories = report.byCategory.take(5)
        if (categories.isNotEmpty()) {
            Spacer(Modifier.height(10.dp))
            Text("Where the money went", color = ChmabaGray900, fontSize = 12.sp, fontWeight = FontWeight.ExtraBold)
            Spacer(Modifier.height(10.dp))
            categories.forEachIndexed { index, row ->
                if (index > 0) Spacer(Modifier.height(9.dp))
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        row.categoryName,
                        color = ChmabaGray900,
                        fontSize = 11.5.sp,
                        fontWeight = FontWeight.Bold,
                        modifier = Modifier.width(110.dp),
                        maxLines = 1,
                    )
                    Box(
                        modifier = Modifier
                            .weight(1f)
                            .height(6.dp)
                            .clip(RoundedCornerShape(99.dp))
                            .background(TrackBg),
                    ) {
                        Box(
                            modifier = Modifier
                                .fillMaxWidth((row.sharePercent / 100.0).toFloat().coerceIn(0f, 1f))
                                .fillMaxHeight()
                                .clip(RoundedCornerShape(99.dp))
                                .background(ShareColors[index % ShareColors.size]),
                        )
                    }
                    Spacer(Modifier.width(10.dp))
                    Text(
                        money(row.amount, currency),
                        color = ChmabaGray900,
                        fontSize = 11.sp,
                        fontWeight = FontWeight.ExtraBold,
                    )
                }
            }
        }
        Spacer(Modifier.height(10.dp))
        Text(
            "Stock purchases are not counted here; their cost enters when the unit is sold.",
            color = ChmabaGray400,
            fontSize = 9.5.sp,
            lineHeight = 13.sp,
        )
    }
}

@Composable
private fun CashFlowCard(report: CashFlowReportDto, currency: String) {
    val net = report.netCash.toDoubleOrNull() ?: 0.0
    val components = listOf(
        "Cash sales" to "+ " + money(report.cashSales, currency),
        "Cash refunds" to "- " + money(report.cashRefunds, currency),
        "Cash expenses" to "- " + money(report.cashExpenses, currency),
        "Cash buybacks" to "- " + money(report.cashBuybacks, currency),
    )
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(ChmabaSurface)
            .padding(16.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text("Cash flow", color = ChmabaGray900, fontSize = 13.sp, fontWeight = FontWeight.ExtraBold)
                Spacer(Modifier.height(2.dp))
                Text("Cash that moved through the drawer", color = ChmabaGray400, fontSize = 10.sp)
            }
            ChmabaBadge(if (net < 0) "Net out" else "Net in", if (net < 0) BadgeTone.Red else BadgeTone.Green)
        }
        Spacer(Modifier.height(10.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(9.dp)) {
            SummaryTile("IN", money(report.cashIn, currency), ChmabaLimeLight, Modifier.weight(1f))
            SummaryTile("OUT", money(report.cashOut, currency), YellowSoft, Modifier.weight(1f))
            SummaryTile("NET", money(report.netCash, currency), if (net < 0) ChmabaPeach else ChmabaLavender, Modifier.weight(1f))
        }
        Spacer(Modifier.height(10.dp))
        components.forEach { (label, value) ->
            Row(
                modifier = Modifier.fillMaxWidth().padding(vertical = 3.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(label, color = ChmabaGray700, fontSize = 11.sp, modifier = Modifier.weight(1f))
                Text(value, color = ChmabaGray900, fontSize = 11.5.sp, fontWeight = FontWeight.Bold)
            }
        }
        Spacer(Modifier.height(6.dp))
        Text(
            "Only cash movements; KHQR, bank and card settlements are excluded.",
            color = ChmabaGray400,
            fontSize = 9.5.sp,
            lineHeight = 13.sp,
        )
    }
}

@Composable
private fun ConsolidatedProfitLossCard(report: ConsolidatedProfitLossDto) {
    val currency = report.baseCurrencyCode
    val net = report.netProfit.toDoubleOrNull() ?: 0.0
    val companyExpenses = report.companyExpenses.toDoubleOrNull() ?: 0.0
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(ChmabaSurface)
            .padding(16.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text("Profit & loss · all stores", color = ChmabaGray900, fontSize = 13.sp, fontWeight = FontWeight.ExtraBold)
                Spacer(Modifier.height(2.dp))
                Text(
                    "${report.storesCount} store${if (report.storesCount == 1) "" else "s"} · in $currency at each day's rate",
                    color = ChmabaGray400,
                    fontSize = 10.sp,
                )
            }
            ChmabaBadge(
                if (net >= 0) "Profit" else "Loss",
                if (net >= 0) BadgeTone.Green else BadgeTone.Red,
            )
        }
        Spacer(Modifier.height(10.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(9.dp)) {
            SummaryTile("REVENUE", money(report.revenue, currency), ChmabaLavender, Modifier.weight(1f))
            SummaryTile("GROSS", money(report.grossProfit, currency), ChmabaLimeLight, Modifier.weight(1f))
        }
        Spacer(Modifier.height(6.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(9.dp)) {
            SummaryTile("EXPENSES", money(report.expensesTotal, currency), YellowSoft, Modifier.weight(1f))
            SummaryTile("NET", money(report.netProfit, currency), if (net < 0) ChmabaPeach else ChmabaLavender, Modifier.weight(1f))
        }
        report.perStore.forEach { store ->
            val storeNet = store.netProfit.toDoubleOrNull() ?: 0.0
            Spacer(Modifier.height(8.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(store.storeName, color = ChmabaGray900, fontSize = 11.5.sp, fontWeight = FontWeight.Bold, maxLines = 1)
                    Text(
                        "${store.currencyCode} · Revenue ${money(store.revenue, currency)} · Expenses ${money(store.expenses, currency)}",
                        color = ChmabaGray400,
                        fontSize = 9.5.sp,
                        maxLines = 1,
                    )
                }
                Spacer(Modifier.width(8.dp))
                Text(
                    money(store.netProfit, currency),
                    color = if (storeNet < 0) Color(0xFFC2564B) else ChmabaGray900,
                    fontSize = 11.5.sp,
                    fontWeight = FontWeight.ExtraBold,
                    maxLines = 1,
                )
            }
        }
        if (companyExpenses > 0.0) {
            Spacer(Modifier.height(8.dp))
            Text(
                "Includes ${money(report.companyExpenses, currency)} of company-wide expenses not allocated to a store.",
                color = ChmabaGray400,
                fontSize = 9.5.sp,
                lineHeight = 13.sp,
            )
        }
        Spacer(Modifier.height(6.dp))
        Text(
            "Each store's statement is translated to $currency at the rate effective when the sale or cost occurred.",
            color = ChmabaGray400,
            fontSize = 9.5.sp,
            lineHeight = 13.sp,
        )
    }
}

@Composable
private fun ConsolidatedCashFlowCard(report: ConsolidatedCashFlowDto) {
    val currency = report.baseCurrencyCode
    val net = report.netCash.toDoubleOrNull() ?: 0.0
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(ChmabaSurface)
            .padding(16.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text("Cash flow · all stores", color = ChmabaGray900, fontSize = 13.sp, fontWeight = FontWeight.ExtraBold)
                Spacer(Modifier.height(2.dp))
                Text(
                    "${report.storesCount} store${if (report.storesCount == 1) "" else "s"} · cash only · $currency",
                    color = ChmabaGray400,
                    fontSize = 10.sp,
                )
            }
            ChmabaBadge(if (net < 0) "Net out" else "Net in", if (net < 0) BadgeTone.Red else BadgeTone.Green)
        }
        Spacer(Modifier.height(10.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(9.dp)) {
            SummaryTile("IN", money(report.cashIn, currency), ChmabaLimeLight, Modifier.weight(1f))
            SummaryTile("OUT", money(report.cashOut, currency), YellowSoft, Modifier.weight(1f))
            SummaryTile("NET", money(report.netCash, currency), if (net < 0) ChmabaPeach else ChmabaLavender, Modifier.weight(1f))
        }
        report.perStore.forEach { store ->
            val storeNet = store.netCash.toDoubleOrNull() ?: 0.0
            Spacer(Modifier.height(8.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(store.storeName, color = ChmabaGray900, fontSize = 11.5.sp, fontWeight = FontWeight.Bold, maxLines = 1)
                    Text(
                        "${store.currencyCode} · In ${money(store.cashIn, currency)} · Out ${money(store.cashOut, currency)}",
                        color = ChmabaGray400,
                        fontSize = 9.5.sp,
                        maxLines = 1,
                    )
                }
                Spacer(Modifier.width(8.dp))
                Text(
                    money(store.netCash, currency),
                    color = if (storeNet < 0) Color(0xFFC2564B) else ChmabaGray900,
                    fontSize = 11.5.sp,
                    fontWeight = FontWeight.ExtraBold,
                    maxLines = 1,
                )
            }
        }
        Spacer(Modifier.height(8.dp))
        Text(
            "Company-wide costs without a store are excluded. Digital settlements are not cash movements.",
            color = ChmabaGray400,
            fontSize = 9.5.sp,
            lineHeight = 13.sp,
        )
    }
}

@Composable
private fun SummaryTile(label: String, value: String, background: Color, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(12.dp))
            .background(background)
            .padding(horizontal = 9.dp, vertical = 8.dp),
    ) {
        Text(label, color = ChmabaGray500, fontSize = 8.sp, fontWeight = FontWeight.Bold, letterSpacing = 0.8.sp)
        Spacer(Modifier.height(2.dp))
        Text(value, color = ChmabaGray900, fontSize = 13.sp, fontWeight = FontWeight.ExtraBold, maxLines = 1)
    }
}

@Composable
private fun CategoryRow(share: MixShare, amount: String, dot: Color) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Box(
            Modifier
                .size(8.dp)
                .clip(CircleShape)
                .background(dot),
        )
        Spacer(Modifier.width(10.dp))
        Text(
            share.label,
            color = ChmabaGray900,
            fontSize = 12.sp,
            fontWeight = FontWeight.Bold,
            modifier = Modifier.weight(1f),
        )
        Text(
            "$amount · ${share.percent}%",
            color = ChmabaGray900,
            fontSize = 12.sp,
            fontWeight = FontWeight.ExtraBold,
        )
    }
}

@Composable
private fun Notice(message: String) {
    Text(message, color = ChmabaGray400, fontSize = 12.sp, modifier = Modifier.padding(20.dp))
}

/** Shown when `GET /reports/summary` fails. */
@Composable
private fun Failed(message: String, onRetry: () -> Unit) {
    Column(modifier = Modifier.padding(20.dp)) {
        Text("Could not load the report", color = ChmabaGray900, fontSize = 13.sp, fontWeight = FontWeight.ExtraBold)
        Spacer(Modifier.height(6.dp))
        Text(message, color = ChmabaGray500, fontSize = 11.5.sp, lineHeight = 17.sp)
        Spacer(Modifier.height(12.dp))
        ChmabaButton(
            onClick = onRetry,
            text = "Try again",
            variant = ButtonVariant.Outline,
            size = ButtonSize.Small,
        )
    }
}

@Composable
private fun AnimatedBars(heights: List<Float>) {
    var grown by remember { mutableStateOf(false) }
    LaunchedEffect(Unit) { grown = true }
    val growth by animateFloatAsState(
        targetValue = if (grown) 1f else 0.04f,
        animationSpec = tween(durationMillis = 550),
        label = "report-bars",
    )
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .height(130.dp),
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalAlignment = Alignment.Bottom,
    ) {
        heights.forEachIndexed { index, fraction ->
            Box(
                modifier = Modifier
                    .weight(1f)
                    .fillMaxHeight(fraction * growth)
                    .clip(RoundedCornerShape(topStart = 5.dp, topEnd = 5.dp))
                    .background(if (index == heights.lastIndex) ChmabaBlue else BarIdle),
            )
        }
    }
}

@Composable
private fun ShareBar(label: String, percent: Int, color: Color) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(
            label,
            color = ChmabaGray900,
            fontSize = 12.sp,
            fontWeight = FontWeight.Bold,
            modifier = Modifier.width(64.dp),
        )
        Box(
            modifier = Modifier
                .weight(1f)
                .height(6.dp)
                .clip(RoundedCornerShape(99.dp))
                .background(TrackBg),
        ) {
            Box(
                modifier = Modifier
                    .fillMaxWidth(percent / 100f)
                    .fillMaxHeight()
                    .clip(RoundedCornerShape(99.dp))
                    .background(color),
            )
        }
        Spacer(Modifier.width(10.dp))
        Text(
            "$percent%",
            color = ChmabaGray900,
            fontSize = 12.sp,
            fontWeight = FontWeight.ExtraBold,
            modifier = Modifier.width(38.dp),
        )
    }
}

@Composable
private fun MetricCard(metric: Metric, modifier: Modifier = Modifier) {
    Column(
        modifier = modifier
            .clip(RoundedCornerShape(16.dp))
            .background(metric.background)
            .padding(14.dp),
    ) {
        Text(
            metric.label.uppercase(),
            color = ChmabaGray500,
            fontSize = 8.5.sp,
            fontWeight = FontWeight.Bold,
            letterSpacing = 0.7.sp,
        )
        Spacer(Modifier.height(6.dp))
        Text(
            metric.value,
            color = ChmabaGray900,
            fontSize = 18.sp,
            fontWeight = FontWeight.ExtraBold,
            letterSpacing = (-0.05).sp,
        )
        Spacer(Modifier.height(3.dp))
        Text(metric.detail, color = ChmabaGray400, fontSize = 9.sp, lineHeight = 13.sp)
    }
}
