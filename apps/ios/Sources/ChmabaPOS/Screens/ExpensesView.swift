import SwiftUI

/// The operating-expense ledger, mirroring the web's Expenses view and the
/// Android `ExpensesScreen`.
///
/// A purchase order is deliberately absent: stock is an asset, and its cost
/// reaches profit & loss as cost of goods when the unit is sold. Rows keep the
/// status the API returns, so a draft or a bill waiting for approval never
/// looks like money already deducted.
struct ExpensesView: View {
    @EnvironmentObject private var session: Session

    let onBack: () -> Void

    /// The status filter chips. `all` sends no status parameter.
    private enum StatusFilter: String, CaseIterable, Hashable {
        case all = "All"
        case posted = "Posted"
        case pending = "Waiting"
        case draft = "Draft"

        var apiValue: String? {
            switch self {
            case .all: return nil
            case .posted: return "posted"
            case .pending: return "pending"
            case .draft: return "draft"
            }
        }
    }

    @State private var expenses: [Expense] = []
    @State private var summary: ExpenseSummary?
    @State private var categories: [ExpenseCategory] = []
    @State private var loading = true
    @State private var error: String?
    @State private var budget: ExpenseBudgetReport?
    @State private var actionError: String?
    @State private var period: ReportPeriod = .thisMonth
    @State private var filter: StatusFilter = .all
    @State private var formTarget: ExpenseFormTarget?
    @State private var actionTarget: Expense?

    var body: some View {
        VStack(spacing: 0) {
            appBar
            PageBody(topPadding: 2) { content }
        }
        .background(ChmabaColor.background)
        .task { await load() }
        .onChange(of: period) { _, _ in Task { await load() } }
        .onChange(of: filter) { _, _ in Task { await load() } }
        .sheet(item: $formTarget) { target in
            ExpenseFormSheet(
                expense: target.expense,
                categories: categories,
                currency: session.currencyCode,
                onSaved: {
                    formTarget = nil
                    Task { await load() }
                },
                onCancel: { formTarget = nil }
            )
        }
        .confirmationDialog(
            actionTarget?.categoryName ?? "Expense",
            isPresented: Binding(
                get: { actionTarget != nil },
                set: { shown in if !shown { actionTarget = nil } }
            ),
            titleVisibility: .visible
        ) {
            if let expense = actionTarget {
                if expense.canEdit {
                    Button("Edit") {
                        actionTarget = nil
                        formTarget = .edit(expense)
                    }
                }
                if expense.canPost {
                    Button("Post now") {
                        actionTarget = nil
                        post(expense)
                    }
                }
                if expense.canVoid {
                    Button("Void expense", role: .destructive) {
                        actionTarget = nil
                        void(expense)
                    }
                }
                if expense.canDelete {
                    Button("Delete draft", role: .destructive) {
                        actionTarget = nil
                        deleteDraft(expense)
                    }
                }
            }
            Button("Cancel", role: .cancel) { actionTarget = nil }
        } message: {
            if let expense = actionTarget {
                Text("\(expense.payee ?? "No payee") · \(expense.dateLabel) · \(money(expense.amountValue, code: expense.currencyCode))")
            }
        }
    }

    private var appBar: some View {
        AppBar(onBack: onBack) {
            HStack(alignment: .top) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Expenses")
                        .font(.system(size: 20, weight: .heavy))
                        .tracking(-0.05)
                        .foregroundStyle(ChmabaColor.textPrimary)
                    Text("Rent, wages and every other cost.")
                        .font(.system(size: 11))
                        .foregroundStyle(ChmabaColor.muted)
                }
                Spacer()
                ChmabaButton(
                    text: "Record",
                    variant: .primary,
                    size: .small,
                    enabled: !categories.isEmpty,
                    leadingIcon: .plus
                ) {
                    formTarget = .create
                }
            }
        }
    }

    @ViewBuilder
    private var content: some View {
        ChipRow(items: ReportPeriod.allCases, title: \.label, selection: $period, segmented: true)
            .padding(.bottom, 12)

        ChipRow(items: StatusFilter.allCases, title: \.rawValue, selection: $filter, segmented: false)
            .padding(.bottom, 12)

        let posted = summary?.postedTotal ?? "0.00"
        let pending = summary?.pendingTotal ?? "0.00"
        let draft = summary?.draftTotal ?? "0.00"
        StatGrid(columns: 3) {
            StatTile(label: "Posted", value: money(decimal(posted), code: session.currencyCode),
                     detail: "\(summary?.postedCount ?? 0) counted", tone: .violet, compact: true)
            StatTile(label: "Waiting", value: money(decimal(pending), code: session.currencyCode),
                     detail: "\(summary?.pendingCount ?? 0) approval", tone: .yellow, compact: true)
            StatTile(label: "Drafts", value: money(decimal(draft), code: session.currencyCode),
                     detail: "\(summary?.draftCount ?? 0) unfinished", tone: .green, compact: true)
        }
        .padding(.bottom, 12)

        if let budget, budget.totalBudgetValue > 0 {
            budgetCard(budget)
                .padding(.bottom, 12)
        }

        if let actionError {
            Text(actionError)
                .font(.system(size: 11))
                .foregroundStyle(BadgeTone.red.foreground)
                .padding(.bottom, 8)
        }

        if loading {
            noticeLine("Loading expenses…")
        } else if let error {
            LoadStateNotice(message: error) { Task { await load() } }
                .frame(maxWidth: .infinity)
                .padding(.top, 20)
        } else if expenses.isEmpty {
            noticeLine("No expenses in this period. Record the first one above.")
        } else {
            PanelList {
                ForEach(Array(expenses.enumerated()), id: \.element.id) { index, expense in
                    ListRow(showsDivider: index < expenses.count - 1) {
                        AnyView(
                            VStack(alignment: .leading, spacing: 2) {
                                Text(expense.categoryName)
                                    .font(.system(size: 12, weight: .bold))
                                    .foregroundStyle(ChmabaColor.textPrimary)
                                    .lineLimit(1)
                                Text(expenseSubtitle(expense))
                                    .font(.system(size: 10))
                                    .foregroundStyle(ChmabaColor.faint)
                                    .lineLimit(1)
                                Text(expense.methodLabel + (expense.recurrence != "none" ? " · repeats" : ""))
                                    .font(.system(size: 10))
                                    .foregroundStyle(ChmabaColor.faint)
                                    .lineLimit(1)
                            }
                        )
                    } trailing: {
                        VStack(alignment: .trailing, spacing: 4) {
                            Text(money(expense.amountValue, code: expense.currencyCode))
                                .font(.system(size: 12, weight: .heavy))
                                .foregroundStyle(ChmabaColor.textPrimary)
                            ChmabaBadge(text: expense.statusLabel, tone: expense.statusTone)
                        }
                    } action: {
                        actionTarget = expense
                    }
                }
            }
        }
    }

    private func expenseSubtitle(_ expense: Expense) -> String {
        [
            expense.payee.flatMap { $0.trimmingCharacters(in: .whitespaces).isEmpty ? nil : $0 },
            expense.spentOn,
            expense.storeName ?? "Company-wide",
        ].compactMap { $0 }.joined(separator: " · ")
    }

    private func noticeLine(_ text: String) -> some View {
        Text(text)
            .font(.system(size: 11))
            .foregroundStyle(ChmabaColor.faint)
            .padding(.top, 10)
    }

    private func budgetCard(_ budget: ExpenseBudgetReport) -> some View {
        let total = budget.totalBudgetValue
        let spent = budget.totalActualValue
        let over = spent > total
        let fraction = total > 0
            ? min(1, max(0, NSDecimalNumber(decimal: spent / total).doubleValue))
            : 0
        let rows = budget.rows.filter { $0.amountValue > 0 }.prefix(3)
        return POSPanel {
            HStack(alignment: .top) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Budget vs actual")
                        .font(.system(size: 13, weight: .heavy))
                        .tracking(-0.025)
                        .foregroundStyle(ChmabaColor.textPrimary)
                    Text("This month, posted expenses only")
                        .font(.system(size: 10))
                        .foregroundStyle(ChmabaColor.faint)
                }
                Spacer()
                ChmabaBadge(text: over ? "Over" : "On track", tone: over ? .red : .green)
            }
            Text("\(money(spent, code: budget.currencyCode)) of \(money(total, code: budget.currencyCode))")
                .font(.system(size: 12, weight: .bold))
                .foregroundStyle(ChmabaColor.textPrimary)
                .padding(.top, 10)
            ProgressTrack(fraction: fraction)
                .padding(.top, 6)
            if !rows.isEmpty {
                VStack(spacing: 6) {
                    ForEach(rows) { row in
                        HStack {
                            Text(row.categoryName)
                                .font(.system(size: 11))
                                .foregroundStyle(ChmabaColor.grey700)
                                .lineLimit(1)
                            Spacer()
                            Text("\(money(row.actualValue, code: budget.currencyCode)) / \(money(row.amountValue, code: budget.currencyCode))")
                                .font(.system(size: 10.5, weight: .bold))
                                .foregroundStyle(row.overBudget ? BadgeTone.red.foreground : ChmabaColor.textPrimary)
                        }
                    }
                }
                .padding(.top, 10)
            }
        }
    }

    private func decimal(_ raw: String) -> Decimal { Decimal(string: raw) ?? 0 }

    private func load() async {
        if expenses.isEmpty { loading = true }
        error = nil
        var path = "expenses?from_date=\(period.from)&limit=100"
        if let to = period.to { path += "&to_date=\(to)" }
        if let status = filter.apiValue { path += "&status=\(status)" }

        do {
            let list: ExpenseList = try await APIClient.shared.get(path, as: ExpenseList.self)
            expenses = list.items
            summary = list.summary
            let fetched: [ExpenseCategory] = try await APIClient.shared.get(
                "expense-categories", as: [ExpenseCategory].self
            )
            categories = fetched.filter { $0.isActive }
            if period == .thisMonth {
                budget = try? await APIClient.shared.get(
                    "expense-budgets?month=\(period.from.prefix(7))",
                    as: ExpenseBudgetReport.self
                )
            } else {
                budget = nil
            }
            loading = false
        } catch let apiError as APIError {
            error = apiError.errorDescription
            loading = false
        } catch {
            self.error = "Could not load expenses."
            loading = false
        }
    }

    private func post(_ expense: Expense) {
        Task {
            actionError = nil
            do {
                let _: Expense = try await APIClient.shared.post(
                    "expenses/\(expense.id)/submit", body: EmptyBody(), as: Expense.self
                )
                await load()
            } catch let apiError as APIError {
                actionError = apiError.errorDescription
            } catch {
                actionError = "Could not post the expense."
            }
        }
    }

    private func void(_ expense: Expense) {
        Task {
            actionError = nil
            do {
                let _: Expense = try await APIClient.shared.post(
                    "expenses/\(expense.id)/void", body: EmptyBody(), as: Expense.self
                )
                await load()
            } catch let apiError as APIError {
                actionError = apiError.errorDescription
            } catch {
                actionError = "Could not void the expense."
            }
        }
    }

    private func deleteDraft(_ expense: Expense) {
        Task {
            actionError = nil
            do {
                let _: [String: Bool] = try await APIClient.shared.delete(
                    "expenses/\(expense.id)", as: [String: Bool].self
                )
                await load()
            } catch let apiError as APIError {
                actionError = apiError.errorDescription
            } catch {
                actionError = "Could not delete the draft."
            }
        }
    }
}

// MARK: - Form

private enum ExpenseFormTarget: Identifiable {
    case create
    case edit(Expense)

    var id: String {
        switch self {
        case .create: return "create"
        case .edit(let expense): return expense.id
        }
    }

    var expense: Expense? {
        if case .edit(let expense) = self { return expense }
        return nil
    }
}

private func parseExpenseDay(_ raw: String?) -> Date {
    guard let raw, !raw.isEmpty else { return Date() }
    let formatter = DateFormatter()
    formatter.dateFormat = "yyyy-MM-dd"
    formatter.locale = Locale(identifier: "en_US_POSIX")
    formatter.timeZone = TimeZone.current
    return formatter.date(from: raw) ?? Date()
}

private func formatExpenseDay(_ date: Date) -> String {
    let formatter = DateFormatter()
    formatter.dateFormat = "yyyy-MM-dd"
    formatter.locale = Locale(identifier: "en_US_POSIX")
    formatter.timeZone = TimeZone.current
    return formatter.string(from: date)
}

private struct MenuOption: Identifiable {
    let id: String
    let label: String
}

private struct ExpenseFormSheet: View {
    let expense: Expense?
    let categories: [ExpenseCategory]
    let currency: String
    let onSaved: () -> Void
    let onCancel: () -> Void

    @State private var date: Date
    @State private var amount: String
    @State private var tax: String
    @State private var categoryId: String
    @State private var payee: String
    @State private var method: String
    @State private var reference: String
    @State private var note: String
    @State private var recurrence: String
    @State private var hasRepeatEnd: Bool
    @State private var repeatEnd: Date
    @State private var saving = false
    @State private var error: String?

    private let methods: [MenuOption] = [
        MenuOption(id: "cash", label: "Cash"), MenuOption(id: "khqr", label: "KHQR"),
        MenuOption(id: "bank", label: "Bank"), MenuOption(id: "card", label: "Card"),
        MenuOption(id: "other", label: "Other"),
    ]
    private let recurrences: [MenuOption] = [
        MenuOption(id: "none", label: "Once"), MenuOption(id: "monthly", label: "Monthly"),
        MenuOption(id: "quarterly", label: "Quarterly"), MenuOption(id: "yearly", label: "Yearly"),
        MenuOption(id: "weekly", label: "Weekly"),
    ]

    init(
        expense: Expense?,
        categories: [ExpenseCategory],
        currency: String,
        onSaved: @escaping () -> Void,
        onCancel: @escaping () -> Void
    ) {
        self.expense = expense
        self.categories = categories
        self.currency = currency
        self.onSaved = onSaved
        self.onCancel = onCancel
        _date = State(initialValue: parseExpenseDay(expense?.spentOn))
        _amount = State(initialValue: expense?.amount ?? "")
        _tax = State(initialValue: expense?.taxAmount ?? "")
        _categoryId = State(initialValue: expense?.categoryId ?? categories.first?.id ?? "")
        _payee = State(initialValue: expense?.payee ?? "")
        _method = State(initialValue: expense?.paymentMethod ?? "cash")
        _reference = State(initialValue: expense?.reference ?? "")
        _note = State(initialValue: expense?.note ?? "")
        _recurrence = State(initialValue: expense?.recurrence ?? "none")
        _hasRepeatEnd = State(initialValue: expense?.recurrenceEndOn != nil)
        _repeatEnd = State(initialValue: parseExpenseDay(expense?.recurrenceEndOn))
    }

    private var editing: Bool { expense != nil }
    private var pendingApproval: Bool { expense?.status == "pending" }
    private var canSave: Bool {
        guard !saving, !categoryId.isEmpty else { return false }
        let parsed = Decimal(string: amount.trimmingCharacters(in: .whitespaces)) ?? 0
        return parsed > 0
    }

    private var categoryName: String {
        categories.first(where: { $0.id == categoryId })?.name ?? "Choose"
    }

    private var methodName: String {
        methods.first(where: { $0.id == method })?.label ?? "Cash"
    }

    private var recurrenceName: String {
        recurrences.first(where: { $0.id == recurrence })?.label ?? "Once"
    }

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                ChmabaButton(text: "Cancel", variant: .ghost, size: .small, action: onCancel)
                Spacer()
                Text(editing ? "Edit expense" : "Record an expense")
                    .font(.system(size: 14, weight: .heavy))
                    .foregroundStyle(ChmabaColor.textPrimary)
                Spacer()
                ChmabaIconView(icon: .wallet, size: 16, color: ChmabaColor.purple)
                    .frame(width: 44, alignment: .trailing)
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)

            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    ChmabaField(label: "Date") {
                        DatePicker("", selection: $date, displayedComponents: .date)
                            .labelsHidden()
                            .datePickerStyle(.compact)
                    }
                    field("Amount", $amount, placeholder: "0.00", keyboard: .decimalPad)
                    menuField(label: "Category", value: categoryName, options: categories.map { MenuOption(id: $0.id, label: $0.name) }) { categoryId = $0 }
                    field("Paid to", $payee, placeholder: "Optional")
                    menuField(label: "Payment method", value: methodName, options: methods) { method = $0 }
                    field("Note", $note, placeholder: "Optional")
                    field("Reference", $reference, placeholder: "Optional")
                    field("Tax included", $tax, placeholder: "Optional", keyboard: .decimalPad)
                    menuField(label: "Repeat", value: recurrenceName, options: recurrences) { recurrence = $0 }

                    if recurrence != "none" {
                        Toggle(isOn: $hasRepeatEnd) {
                            Text("Repeat until a date")
                                .font(.system(size: 11.5, weight: .bold))
                                .foregroundStyle(ChmabaColor.grey700)
                        }
                        .tint(ChmabaColor.purple)
                        if hasRepeatEnd {
                            ChmabaField(label: "Repeat until") {
                                DatePicker("", selection: $repeatEnd, displayedComponents: .date)
                                    .labelsHidden()
                                    .datePickerStyle(.compact)
                            }
                        }
                        Text("The next bill posts itself on its date.")
                            .font(.system(size: 10))
                            .foregroundStyle(ChmabaColor.muted)
                    }

                    if let error {
                        Text(error)
                            .font(.system(size: 11))
                            .lineSpacing(2)
                            .foregroundStyle(BadgeTone.red.foreground)
                            .fixedSize(horizontal: false, vertical: true)
                    }

                    HStack(spacing: 8) {
                        if !pendingApproval {
                            ChmabaButton(
                                text: "Save draft",
                                variant: .outline,
                                size: .medium,
                                enabled: canSave,
                                fullWidth: true
                            ) {
                                Task { await save(submit: false) }
                            }
                        }
                        ChmabaButton(
                            text: saving ? "Saving…" : (pendingApproval ? "Save changes" : (editing ? "Save & post" : "Record")),
                            variant: .primary,
                            size: .medium,
                            enabled: canSave,
                            fullWidth: true,
                            loading: saving
                        ) {
                            Task { await save(submit: !pendingApproval) }
                        }
                    }
                    .padding(.top, 4)
                    .padding(.bottom, 8)
                }
                .padding(.horizontal, 16)
                .padding(.top, 4)
            }
        }
        .background(ChmabaColor.background)
    }

    private func field(
        _ label: String,
        _ binding: Binding<String>,
        placeholder: String,
        keyboard: UIKeyboardType = .default
    ) -> some View {
        ChmabaField(label: label) {
            TextField(placeholder, text: binding)
                .font(.system(size: 13))
                .keyboardType(keyboard)
                .textInputAutocapitalization(keyboard == .default ? .words : .never)
                .autocorrectionDisabled(keyboard != .default)
        }
    }

    private func menuField(
        label: String,
        value: String,
        options: [MenuOption],
        onSelect: @escaping (String) -> Void
    ) -> some View {
        ChmabaField(label: label) {
            Menu {
                ForEach(options) { option in
                    Button(option.label) { onSelect(option.id) }
                }
            } label: {
                HStack {
                    Text(value)
                        .font(.system(size: 13))
                        .foregroundStyle(ChmabaColor.textPrimary)
                    Spacer()
                    ChmabaIconView(icon: .chevronDown, size: 12, color: ChmabaColor.muted)
                }
            }
        }
    }

    private func save(submit: Bool) async {
        guard canSave else { return }
        saving = true
        error = nil

        let trimmedAmount = amount.trimmingCharacters(in: .whitespaces)
        let trimmedTax = tax.trimmingCharacters(in: .whitespaces)
        let payload = ExpenseRequest(
            spentOn: formatExpenseDay(date),
            amount: trimmedAmount,
            categoryId: categoryId,
            taxAmount: trimmedTax.isEmpty ? "0" : trimmedTax,
            payee: payee.trimmingCharacters(in: .whitespacesAndNewlines),
            paymentMethod: method,
            reference: reference.trimmingCharacters(in: .whitespacesAndNewlines),
            note: note.trimmingCharacters(in: .whitespacesAndNewlines),
            recurrence: recurrence,
            recurrenceEndOn: recurrence == "none" || !hasRepeatEnd ? nil : formatExpenseDay(repeatEnd),
            submit: submit
        )

        do {
            if let expense {
                let _: Expense = try await APIClient.shared.patch(
                    "expenses/\(expense.id)", body: payload, as: Expense.self
                )
            } else {
                let _: Expense = try await APIClient.shared.post(
                    "expenses", body: payload, as: Expense.self
                )
            }
            onSaved()
        } catch let apiError as APIError {
            if case .http(let status, _) = apiError, status == 403 {
                error = "Your role cannot record expenses in this workspace."
            } else {
                error = apiError.errorDescription
            }
        } catch {
            self.error = "Could not save the expense."
        }
        saving = false
    }
}
