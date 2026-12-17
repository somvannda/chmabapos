import SwiftUI

/// Reports, ported from `data-screen="reports"` in
/// apps/android/prototype/mobile-ui.html, reading `GET /reports/summary`.
///
/// The prototype's header shows a date-range chip ("Oct 1 – Oct 8") and a "Compare"
/// chip. Neither has an API behind it, and the Android client replaced them with the
/// five `ReportPeriod` windows. Same here -- a control that cannot do anything is
/// worse than one that does less.
struct ReportsView: View {
    @EnvironmentObject private var session: Session

    let onBack: () -> Void

    @State private var summary: ReportSummary?
    @State private var loading = true
    @State private var error: String?
    @State private var period: ReportPeriod = .today
    /// The operating-expense statement for the same window, when the plan allows it.
    /// Kept separate from [summary] so a refusal on the advanced report never hides
    /// the sales report beside it.
    @State private var profitLoss: ProfitLossReport?
    /// The cash statement for the same window.
    @State private var cashFlow: CashFlowReport?
    /// Profit and loss across every store the member can see, when the plan allows it.
    @State private var consolidatedProfitLoss: ConsolidatedProfitLossReport?
    /// Cash flow across every store the member can see, when the plan allows it.
    @State private var consolidatedCashFlow: ConsolidatedCashFlowReport?

    private var currency: String { summary?.currency ?? session.currencyCode }

    var body: some View {
        VStack(spacing: 0) {
            appBar
            PageBody(topPadding: 2) { content }
        }
        .background(ChmabaColor.background)
        .task { await load() }
    }

    private var appBar: some View {
        AppBar {
            HStack(spacing: 10) {
                IconButton(icon: .chevronLeft, action: onBack)
                VStack(alignment: .leading, spacing: 2) {
                    Text("Reports")
                        .font(.system(size: 20, weight: .heavy))
                        .tracking(-0.05)
                        .foregroundStyle(ChmabaColor.textPrimary)
                    Text(periodSubtitle)
                        .font(.system(size: 11))
                        .foregroundStyle(ChmabaColor.muted)
                }
                Spacer()
                IconButton(icon: .download) {
                    // TODO: export, once the CSV endpoint is wired.
                }
            }
        }
    }

    private var periodSubtitle: String {
        guard let summary, let from = summary.fromDate else {
            return "Sales for the selected period."
        }
        return summary.toDate.map { "\(from) – \($0)" } ?? "Since \(from)"
    }

    @ViewBuilder
    private var content: some View {
        ChipRow(items: ReportPeriod.allCases, title: \.label, selection: $period, segmented: true)
            .padding(.bottom, 12)
            .onChange(of: period) { _, _ in Task { await load() } }

        if loading {
            noticeLine("Loading the report…")
        } else if let error {
            LoadStateNotice(message: error) { Task { await load() } }
                .frame(maxWidth: .infinity)
                .padding(.top, 20)
        } else if let summary {
            StatGrid(columns: 2) {
                StatTile(
                    label: "Gross sales",
                    value: money(decimal(summary.grossSales), code: currency),
                    detail: "Before discounts",
                    tone: .violet, compact: true
                )
                StatTile(
                    label: "Net sales",
                    value: money(summary.effectiveNet, code: currency),
                    detail: "After discounts & refunds",
                    tone: .green, compact: true
                )
                StatTile(
                    label: "Transactions",
                    value: "\(summary.transactions)",
                    detail: String(format: "%.1f avg. per day", summary.averagePerDay),
                    tone: .red, compact: true
                )
                StatTile(
                    label: "Refunds",
                    value: money(decimal(summary.refunds), code: currency),
                    detail: summary.refundsCount == 1 ? "1 order" : "\(summary.refundsCount) orders",
                    tone: .yellow, compact: true
                )
            }

            salesByDay(summary)
            if let profitLoss {
                profitLossCard(profitLoss)
            }
            if let cashFlow {
                cashFlowCard(cashFlow)
            }
            if let consolidatedProfitLoss {
                consolidatedProfitLossCard(consolidatedProfitLoss)
            }
            if let consolidatedCashFlow {
                consolidatedCashFlowCard(consolidatedCashFlow)
            }
            breakdown("Payment breakdown", rows: summary.paymentMethods, empty: "No payments recorded in this period.")
            breakdown("Top categories", rows: summary.categorySales, empty: "No category sales in this period.")
        }
    }

    private func salesByDay(_ summary: ReportSummary) -> some View {
        POSPanel {
            HStack(alignment: .top) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Sales by day")
                        .font(.system(size: 13, weight: .heavy))
                        .tracking(-0.025)
                        .foregroundStyle(ChmabaColor.textPrimary)
                    Text("\(summary.dailySales.count) day\(summary.dailySales.count == 1 ? "" : "s")")
                        .font(.system(size: 11))
                        .foregroundStyle(Color(hex: 0x999AA4))
                }
                Spacer()
                ChmabaBadge(text: "\(summary.dailySales.count) days", tone: .green)
            }

            if summary.dailySales.isEmpty {
                noticeLine("No paid sales in this period.")
            } else {
                SalesChart(days: summary.dailySales, height: 130)
                    .padding(.top, 14)
            }
        }
        .padding(.top, 12)
    }

    private func profitLossCard(_ report: ProfitLossReport) -> some View {
        let net = Decimal(string: report.netProfit) ?? 0
        var lines: [(String, String, String)] = [
            ("Revenue", money(decimal(report.netRevenue), code: currency), "Net of refunds"),
            ("Cost of goods", "-" + money(decimal(report.costOfGoods), code: currency), "Cost of sold units"),
            ("Gross profit", money(decimal(report.grossProfit), code: currency),
             String(format: "%.1f%% margin", report.grossMarginPercent)),
            ("Warranty claims", "-" + money(decimal(report.warrantyClaims), code: currency),
             "Resolved repairs and replacements"),
            ("Stock written off", "-" + money(decimal(report.writeOffs), code: currency),
             "Scrapped or written-down stock"),
            ("Contribution", money(decimal(report.contributionProfit), code: currency),
             String(format: "%.1f%% of revenue", report.contributionMarginPercent)),
            ("Operating expenses", "-" + money(decimal(report.expensesTotal), code: currency),
             "\(report.expenseCount) posted"),
            ("Unpaid bills (accrued)", "-" + money(decimal(report.accruedBills), code: currency),
             "\(report.accruedBillCount) open"),
            ("Net profit", money(decimal(report.netProfit), code: currency),
             String(format: "%.1f%% of revenue", report.netMarginPercent)),
        ]
        if (Decimal(string: report.warrantySupplierCredits) ?? 0) > 0 {
            lines.insert(
                ("Supplier warranty credits",
                 "+" + money(decimal(report.warrantySupplierCredits), code: currency),
                 "Reimbursed by suppliers"),
                at: 4
            )
        }
        return POSPanel {
            HStack(alignment: .top) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Profit & loss")
                        .font(.system(size: 13, weight: .heavy))
                        .tracking(-0.025)
                        .foregroundStyle(ChmabaColor.textPrimary)
                    Text("\(report.fromDate) – \(report.toDate)")
                        .font(.system(size: 10))
                        .foregroundStyle(Color(hex: 0x999AA4))
                }
                Spacer()
                ChmabaBadge(text: net >= 0 ? "Profit" : "Loss", tone: net >= 0 ? .green : .red, showDot: true)
            }

            VStack(spacing: 0) {
                ForEach(lines.indices, id: \.self) { index in
                    let line = lines[index]
                    HStack(alignment: .top) {
                        VStack(alignment: .leading, spacing: 1) {
                            Text(line.0)
                                .font(.system(size: 11.5, weight: line.0 == "Net profit" ? .heavy : .bold))
                                .foregroundStyle(ChmabaColor.textPrimary)
                            Text(line.2)
                                .font(.system(size: 9.5))
                                .foregroundStyle(ChmabaColor.faint)
                        }
                        Spacer()
                        Text(line.1)
                            .font(.system(size: 12, weight: line.0 == "Net profit" ? .heavy : .semibold))
                            .foregroundStyle(line.0 == "Net profit" && net < 0
                                             ? BadgeTone.red.foreground
                                             : ChmabaColor.textPrimary)
                    }
                    .padding(.vertical, 5)
                }
            }
            .padding(.top, 10)

            let categories = Array(report.byCategory.prefix(5))
            if !categories.isEmpty {
                Text("Where the money went")
                    .font(.system(size: 11.5, weight: .heavy))
                    .foregroundStyle(ChmabaColor.textPrimary)
                    .padding(.top, 10)
                VStack(spacing: 9) {
                    ForEach(categories) { row in
                        HStack(spacing: 9) {
                            VStack(alignment: .leading, spacing: 4) {
                                Text(row.categoryName)
                                    .font(.system(size: 11, weight: .bold))
                                    .foregroundStyle(ChmabaColor.textPrimary)
                                    .lineLimit(1)
                                ProgressTrack(fraction: max(0, min(1, row.sharePercent / 100)))
                            }
                            Text(money(decimal(row.amount), code: currency))
                                .font(.system(size: 11, weight: .heavy))
                                .foregroundStyle(ChmabaColor.textPrimary)
                        }
                    }
                }
                .padding(.top, 10)
            }

            Text("Stock purchases are not counted here; their cost enters when the unit is sold.")
                .font(.system(size: 9.5))
                .foregroundStyle(ChmabaColor.faint)
                .padding(.top, 10)
        }
        .padding(.top, 12)
    }

    private func cashFlowCard(_ report: CashFlowReport) -> some View {
        let net = report.netCashValue
        let components: [(String, String)] = [
            ("Cash sales", "+ " + money(decimal(report.cashSales), code: currency)),
            ("Cash refunds", "- " + money(decimal(report.cashRefunds), code: currency)),
            ("Cash expenses", "- " + money(decimal(report.cashExpenses), code: currency)),
            ("Cash buybacks", "- " + money(decimal(report.cashBuybacks), code: currency)),
        ]
        return POSPanel {
            HStack(alignment: .top) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Cash flow")
                        .font(.system(size: 13, weight: .heavy))
                        .tracking(-0.025)
                        .foregroundStyle(ChmabaColor.textPrimary)
                    Text("Cash that moved through the drawer")
                        .font(.system(size: 10))
                        .foregroundStyle(ChmabaColor.faint)
                }
                Spacer()
                ChmabaBadge(text: net < 0 ? "Net out" : "Net in", tone: net < 0 ? .red : .green)
            }
            StatGrid(columns: 3) {
                StatTile(label: "In", value: money(decimal(report.cashIn), code: currency),
                         tone: .green, compact: true)
                StatTile(label: "Out", value: money(decimal(report.cashOut), code: currency),
                         tone: .yellow, compact: true)
                StatTile(label: "Net", value: money(decimal(report.netCash), code: currency),
                         tone: net < 0 ? .red : .violet, compact: true)
            }
            .padding(.top, 10)
            VStack(spacing: 6) {
                ForEach(components.indices, id: \.self) { index in
                    let row = components[index]
                    HStack {
                        Text(row.0)
                            .font(.system(size: 11))
                            .foregroundStyle(ChmabaColor.grey700)
                        Spacer()
                        Text(row.1)
                            .font(.system(size: 11.5, weight: .semibold))
                            .foregroundStyle(ChmabaColor.textPrimary)
                    }
                }
            }
            .padding(.top, 10)
            Text("Only cash movements; KHQR, bank and card settlements are excluded.")
                .font(.system(size: 9.5))
                .foregroundStyle(ChmabaColor.faint)
                .padding(.top, 8)
        }
        .padding(.top, 12)
    }

    private func consolidatedProfitLossCard(_ report: ConsolidatedProfitLossReport) -> some View {
        let currency = report.baseCurrencyCode
        let net = report.netProfitValue
        return POSPanel {
            HStack(alignment: .top) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Profit & loss · all stores")
                        .font(.system(size: 13, weight: .heavy))
                        .tracking(-0.025)
                        .foregroundStyle(ChmabaColor.textPrimary)
                    Text("\(report.storesCount) store\(report.storesCount == 1 ? "" : "s") · in \(currency) at each day's rate")
                        .font(.system(size: 10))
                        .foregroundStyle(ChmabaColor.faint)
                }
                Spacer()
                ChmabaBadge(text: net >= 0 ? "Profit" : "Loss", tone: net >= 0 ? .green : .red, showDot: true)
            }

            StatGrid(columns: 2) {
                StatTile(label: "Revenue", value: money(decimal(report.revenue), code: currency),
                         detail: "All stores", tone: .violet, compact: true)
                StatTile(label: "Gross profit", value: money(decimal(report.grossProfit), code: currency),
                         detail: "After cost of goods", tone: .green, compact: true)
                StatTile(label: "Expenses", value: money(decimal(report.expensesTotal), code: currency),
                         detail: "Store + company-wide", tone: .yellow, compact: true)
                StatTile(label: "Net profit", value: money(decimal(report.netProfit), code: currency),
                         detail: net >= 0 ? "Profit" : "Loss", tone: net >= 0 ? .green : .red, compact: true)
            }
            .padding(.top, 10)

            if !report.perStore.isEmpty {
                VStack(spacing: 8) {
                    ForEach(report.perStore) { store in
                        HStack(alignment: .top) {
                            VStack(alignment: .leading, spacing: 1) {
                                Text(store.storeName)
                                    .font(.system(size: 11.5, weight: .bold))
                                    .foregroundStyle(ChmabaColor.textPrimary)
                                    .lineLimit(1)
                                Text("\(store.currencyCode) · Revenue \(money(decimal(store.revenue), code: currency)) · Expenses \(money(decimal(store.expenses), code: currency))")
                                    .font(.system(size: 9.5))
                                    .foregroundStyle(ChmabaColor.faint)
                                    .lineLimit(1)
                            }
                            Spacer(minLength: 8)
                            Text(money(decimal(store.netProfit), code: currency))
                                .font(.system(size: 11.5, weight: .heavy))
                                .foregroundStyle(store.netProfitValue < 0
                                                 ? BadgeTone.red.foreground
                                                 : ChmabaColor.textPrimary)
                                .lineLimit(1)
                        }
                    }
                }
                .padding(.top, 10)
            }

            if report.companyExpensesValue > 0 {
                Text("Includes \(money(report.companyExpensesValue, code: currency)) of company-wide expenses not allocated to a store.")
                    .font(.system(size: 9.5))
                    .foregroundStyle(ChmabaColor.faint)
                    .padding(.top, 8)
            }

            Text("Each store's statement is translated to \(currency) at the rate effective when the sale or cost occurred.")
                .font(.system(size: 9.5))
                .foregroundStyle(ChmabaColor.faint)
                .padding(.top, 8)
        }
        .padding(.top, 12)
    }

    private func consolidatedCashFlowCard(_ report: ConsolidatedCashFlowReport) -> some View {
        let currency = report.baseCurrencyCode
        let net = report.netCashValue
        return POSPanel {
            HStack(alignment: .top) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Cash flow · all stores")
                        .font(.system(size: 13, weight: .heavy))
                        .tracking(-0.025)
                        .foregroundStyle(ChmabaColor.textPrimary)
                    Text("\(report.storesCount) store\(report.storesCount == 1 ? "" : "s") · cash only · \(currency)")
                        .font(.system(size: 10))
                        .foregroundStyle(ChmabaColor.faint)
                }
                Spacer()
                ChmabaBadge(text: net < 0 ? "Net out" : "Net in", tone: net < 0 ? .red : .green)
            }

            StatGrid(columns: 3) {
                StatTile(label: "In", value: money(decimal(report.cashIn), code: currency),
                         tone: .green, compact: true)
                StatTile(label: "Out", value: money(decimal(report.cashOut), code: currency),
                         tone: .yellow, compact: true)
                StatTile(label: "Net", value: money(decimal(report.netCash), code: currency),
                         tone: net < 0 ? .red : .violet, compact: true)
            }
            .padding(.top, 10)

            if !report.perStore.isEmpty {
                VStack(spacing: 8) {
                    ForEach(report.perStore) { store in
                        HStack(alignment: .top) {
                            VStack(alignment: .leading, spacing: 1) {
                                Text(store.storeName)
                                    .font(.system(size: 11.5, weight: .bold))
                                    .foregroundStyle(ChmabaColor.textPrimary)
                                    .lineLimit(1)
                                Text("\(store.currencyCode) · In \(money(decimal(store.cashIn), code: currency)) · Out \(money(decimal(store.cashOut), code: currency))")
                                    .font(.system(size: 9.5))
                                    .foregroundStyle(ChmabaColor.faint)
                                    .lineLimit(1)
                            }
                            Spacer(minLength: 8)
                            Text(money(decimal(store.netCash), code: currency))
                                .font(.system(size: 11.5, weight: .heavy))
                                .foregroundStyle(store.netCashValue < 0
                                                 ? BadgeTone.red.foreground
                                                 : ChmabaColor.textPrimary)
                                .lineLimit(1)
                        }
                    }
                }
                .padding(.top, 10)
            }

            Text("Company-wide costs without a store are excluded. Digital settlements are not cash movements.")
                .font(.system(size: 9.5))
                .foregroundStyle(ChmabaColor.faint)
                .padding(.top, 8)
        }
        .padding(.top, 12)
    }

    private func breakdown(_ title: String, rows: [MixRow], empty: String) -> some View {        let mix = salesMix(rows)
        return POSPanel {
            SectionHeading(title: title)

            if mix.isEmpty {
                noticeLine(empty)
            } else {
                VStack(spacing: 10) {
                    ForEach(Array(mix.enumerated()), id: \.element.id) { index, share in
                        HStack(spacing: 9) {
                            Circle()
                                .fill(shareColour(index))
                                .frame(width: 6, height: 6)
                            VStack(alignment: .leading, spacing: 4) {
                                Text(share.label)
                                    .font(.system(size: 11, weight: .bold))
                                    .foregroundStyle(ChmabaColor.textPrimary)
                                    .lineLimit(1)
                                ProgressTrack(fraction: Double(share.percent) / 100)
                            }
                            Text("\(share.percent)%")
                                .font(.system(size: 12, weight: .heavy))
                                .foregroundStyle(ChmabaColor.textPrimary)
                                .frame(width: 38, alignment: .trailing)
                        }
                    }
                }
                .padding(.top, 12)
            }
        }
        .padding(.top, 12)
    }

    /// The prototype's own cycle: purple, lime, peach, lavender-violet, grey.
    private func shareColour(_ index: Int) -> Color {
        [ChmabaColor.purple, ChmabaColor.lime, ChmabaColor.peach,
         Color(hex: 0xB9B2FA), ChmabaColor.grey400][index % 5]
    }

    private func noticeLine(_ text: String) -> some View {
        Text(text)
            .font(.system(size: 11))
            .foregroundStyle(ChmabaColor.faint)
            .padding(.top, 10)
    }

    private func decimal(_ raw: String?) -> Decimal { Decimal(string: raw ?? "0") ?? 0 }

    private func load() async {
        if summary == nil { loading = true }
        error = nil

        var path = "reports/summary?from_date=\(period.from)"
        if let to = period.to { path += "&to_date=\(to)" }

        do {
            summary = try await APIClient.shared.get(path, as: ReportSummary.self)
            loading = false
        } catch let apiError as APIError {
            error = apiError.errorDescription
            loading = false
        } catch {
            self.error = "Could not load the report."
            loading = false
        }

        // Profit and loss is an advanced report and needs the expense permission.
        // A refusal leaves the sales report readable rather than replacing it.
        profitLoss = nil
        cashFlow = nil
        if session.planFeatures.contains("advanced_reports") {
            var pnlPath = "reports/profit-loss?from_date=\(period.from)&compare=true"
            if let to = period.to { pnlPath += "&to_date=\(to)" }
            profitLoss = try? await APIClient.shared.get(pnlPath, as: ProfitLossReport.self)
            var cashPath = "reports/cash-flow?from_date=\(period.from)&compare=true"
            if let to = period.to { cashPath += "&to_date=\(to)" }
            cashFlow = try? await APIClient.shared.get(cashPath, as: CashFlowReport.self)
        }

        // Consolidated statements also need the consolidated_reports feature; the API
        // refuses roles that cannot see the whole company, so a failure leaves them out.
        consolidatedProfitLoss = nil
        consolidatedCashFlow = nil
        if session.planFeatures.contains("consolidated_reports") {
            var pnlPath = "reports/consolidated/profit-loss?from_date=\(period.from)"
            if let to = period.to { pnlPath += "&to_date=\(to)" }
            consolidatedProfitLoss = try? await APIClient.shared.get(pnlPath, as: ConsolidatedProfitLossReport.self)
            var flowPath = "reports/consolidated/cash-flow?from_date=\(period.from)"
            if let to = period.to { flowPath += "&to_date=\(to)" }
            consolidatedCashFlow = try? await APIClient.shared.get(flowPath, as: ConsolidatedCashFlowReport.self)
        }
    }
}
