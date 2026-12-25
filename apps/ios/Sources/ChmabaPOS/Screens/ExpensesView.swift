import PhotosUI
import SwiftUI
import UIKit

/// The operating-expense ledger, mirroring the web's Expenses view and the
/// Android `ExpensesScreen`.
///
/// A purchase order is deliberately absent: stock is an asset, and its cost
/// reaches profit & loss as cost of goods when the unit is sold. Rows keep the
/// status the API returns, so a draft or a bill waiting for approval never
/// looks like money already deducted.
struct ExpensesView: View {
    @EnvironmentObject private var session: Session
    @Environment(\.openURL) private var openURL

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
            if case .budget = target {
                BudgetEditSheet(
                    rows: budget?.rows ?? [],
                    categories: categories,
                    month: String(period.from.prefix(7)),
                    currency: session.currencyCode,
                    onSaved: {
                        formTarget = nil
                        Task { await load() }
                    },
                    onCancel: { formTarget = nil }
                )
            } else {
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
                if let url = APIConfig.mediaURL(expense.receiptUrl) {
                    Button("View receipt") {
                        actionTarget = nil
                        openURL(url)
                    }
                }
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

        if period == .thisMonth, let budget {
            if budget.totalBudgetValue > 0 {
                budgetCard(budget)
                    .padding(.bottom, 12)
            } else {
                setBudgetCard
                    .padding(.bottom, 12)
            }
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
                                Text(expense.methodLabel
                                     + (expense.recurrence != "none" ? " · repeats" : "")
                                     + (expense.receiptUrl == nil ? "" : " · receipt attached"))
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

    private var setBudgetCard: some View {
        POSPanel {
            HStack(spacing: 10) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("No budget for this month")
                        .font(.system(size: 12, weight: .heavy))
                        .foregroundStyle(ChmabaColor.textPrimary)
                    Text("Set a limit per category to spot overspending early.")
                        .font(.system(size: 10))
                        .foregroundStyle(ChmabaColor.faint)
                }
                Spacer()
                ChmabaButton(text: "Set budget", variant: .soft, size: .small) {
                    formTarget = .budget
                }
            }
        }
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
                HStack(spacing: 8) {
                    ChmabaBadge(text: over ? "Over" : "On track", tone: over ? .red : .green)
                    ChmabaButton(text: "Edit", variant: .soft, size: .small) {
                        formTarget = .budget
                    }
                }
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
    case budget

    var id: String {
        switch self {
        case .create: return "create"
        case .edit(let expense): return expense.id
        case .budget: return "budget"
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
    @State private var receiptUrl: String?
    @State private var uploadingReceipt = false
    @State private var receiptError: String?
    @State private var receiptPickerShown = false
    @State private var pickedPhoto: PhotosPickerItem?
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
        _receiptUrl = State(initialValue: expense?.receiptUrl)
    }

    private var editing: Bool { expense != nil }
    private var pendingApproval: Bool { expense?.status == "pending" }
    private var canSave: Bool {
        guard !saving, !uploadingReceipt, !categoryId.isEmpty else { return false }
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

                    receiptField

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

    private var receiptField: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text("Receipt")
                .font(.system(size: 12, weight: .semibold))
                .foregroundStyle(ChmabaColor.grey700)
            VStack(alignment: .leading, spacing: 8) {
                VStack(alignment: .leading, spacing: 2) {
                    Text(receiptUrl == nil ? "No photo attached" : "Photo attached")
                        .font(.system(size: 12, weight: .bold))
                        .foregroundStyle(ChmabaColor.textPrimary)
                    Text(receiptUrl == nil
                         ? "Optional photo of the bill, kept with the record."
                         : "Upload another to replace it.")
                        .font(.system(size: 10))
                        .foregroundStyle(ChmabaColor.faint)
                        .fixedSize(horizontal: false, vertical: true)
                }
                HStack(spacing: 8) {
                    Spacer(minLength: 6)
                    if let url = APIConfig.mediaURL(receiptUrl) {
                        Link("View", destination: url)
                            .font(.system(size: 11, weight: .bold))
                            .foregroundStyle(ChmabaColor.purple)
                    }
                    ChmabaButton(
                        text: uploadingReceipt ? "Uploading…" : (receiptUrl == nil ? "Upload" : "Replace"),
                        variant: .outline,
                        size: .small,
                        enabled: !uploadingReceipt && !saving
                    ) {
                        receiptError = nil
                        receiptPickerShown = true
                    }
                }
            }
            if let receiptError {
                Text(receiptError)
                    .font(.system(size: 10))
                    .foregroundStyle(BadgeTone.red.foreground)
                    .fixedSize(horizontal: false, vertical: true)
            }
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 10)
        .background(ChmabaColor.surface, in: RoundedRectangle(cornerRadius: 12))
        .overlay {
            RoundedRectangle(cornerRadius: 12).strokeBorder(ChmabaColor.border, lineWidth: 1)
        }
        .photosPicker(isPresented: $receiptPickerShown, selection: $pickedPhoto, matching: .images)
        .onChange(of: pickedPhoto) { _, item in
            guard let item else { return }
            Task { await uploadReceipt(item) }
        }
    }

    /// Reads the picked photo, scales it to at most 1600px on its longer side and
    /// uploads it as JPEG so it fits the media route's 5 MB cap. HEIC picks from the
    /// library are converted because the route accepts only png/jpg/jpeg/webp/gif.
    private func uploadReceipt(_ item: PhotosPickerItem) async {
        uploadingReceipt = true
        receiptError = nil
        defer {
            uploadingReceipt = false
            pickedPhoto = nil
        }
        do {
            guard let source = try await item.loadTransferable(type: Data.self),
                  let jpeg = Self.receiptJpeg(from: source) else {
                receiptError = "Could not read that photo."
                return
            }
            guard jpeg.count <= 5_000_000 else {
                receiptError = "That photo is larger than 5 MB. Choose a smaller one."
                return
            }
            let filename = "receipt-\(Int(Date().timeIntervalSince1970)).jpg"
            let asset: MediaAsset = try await APIClient.shared.uploadImage(
                "media/assets",
                filename: filename,
                mimeType: "image/jpeg",
                data: jpeg,
                as: MediaAsset.self
            )
            receiptUrl = asset.url
        } catch let apiError as APIError {
            receiptError = apiError.errorDescription
        } catch {
            receiptError = "Could not upload the receipt."
        }
    }

    private static func receiptJpeg(from data: Data) -> Data? {
        guard let image = UIImage(data: data) else { return nil }
        let maxSide: CGFloat = 1600
        let longer = max(image.size.width, image.size.height)
        let scale = longer > maxSide ? maxSide / longer : 1
        let size = CGSize(width: (image.size.width * scale).rounded(), height: (image.size.height * scale).rounded())
        let renderer = UIGraphicsImageRenderer(size: size)
        let resized = renderer.image { _ in image.draw(in: CGRect(origin: .zero, size: size)) }
        return resized.jpegData(compressionQuality: 0.8)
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
            receiptUrl: receiptUrl,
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

// MARK: - Budget sheet

private struct BudgetEditSheet: View {
    let rows: [ExpenseBudgetRow]
    let month: String
    let currency: String
    let onSaved: () -> Void
    let onCancel: () -> Void

    @State private var values: [String: String]
    @State private var saving = false
    @State private var error: String?

    init(
        rows: [ExpenseBudgetRow],
        categories: [ExpenseCategory],
        month: String,
        currency: String,
        onSaved: @escaping () -> Void,
        onCancel: @escaping () -> Void
    ) {
        let source: [ExpenseBudgetRow] = rows.isEmpty
            ? categories.map {
                ExpenseBudgetRow(
                    categoryId: $0.id, categoryName: $0.name, amount: "0.00", actual: "0.00",
                    variance: "0.00", variancePercent: 0, overBudget: false, isActive: true
                )
            }
            : rows
        self.rows = source
        self.month = month
        self.currency = currency
        self.onSaved = onSaved
        self.onCancel = onCancel
        var initial: [String: String] = [:]
        for row in source {
            initial[row.categoryId] = row.amountValue > 0 ? row.amount : ""
        }
        _values = State(initialValue: initial)
    }

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                ChmabaButton(text: "Cancel", variant: .ghost, size: .small, action: onCancel)
                Spacer()
                Text("Budget for \(month)")
                    .font(.system(size: 14, weight: .heavy))
                    .foregroundStyle(ChmabaColor.textPrimary)
                Spacer()
                ChmabaIconView(icon: .wallet, size: 16, color: ChmabaColor.purple)
                    .frame(width: 44, alignment: .trailing)
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)

            ScrollView {
                VStack(alignment: .leading, spacing: 10) {
                    Text("Set a monthly limit per category. Blank or zero means no limit.")
                        .font(.system(size: 10))
                        .foregroundStyle(ChmabaColor.faint)

                    ForEach(rows) { row in
                        HStack(spacing: 8) {
                            VStack(alignment: .leading, spacing: 2) {
                                Text(row.categoryName)
                                    .font(.system(size: 12, weight: .bold))
                                    .foregroundStyle(row.isActive ? ChmabaColor.textPrimary : ChmabaColor.faint)
                                    .lineLimit(1)
                                Text("Spent \(money(row.actualValue, code: currency))")
                                    .font(.system(size: 9.5))
                                    .foregroundStyle(ChmabaColor.faint)
                            }
                            Spacer()
                            TextField(
                                "No budget",
                                text: Binding(
                                    get: { values[row.categoryId] ?? "" },
                                    set: { values[row.categoryId] = $0 }
                                )
                            )
                            .font(.system(size: 12, weight: .bold))
                            .keyboardType(.decimalPad)
                            .multilineTextAlignment(.trailing)
                            .padding(.horizontal, 8)
                            .frame(width: 98, height: 34)
                            .background(ChmabaColor.background, in: RoundedRectangle(cornerRadius: 9))
                            .overlay {
                                RoundedRectangle(cornerRadius: 9).strokeBorder(ChmabaColor.border, lineWidth: 1)
                            }
                        }
                        .padding(.horizontal, 10)
                        .padding(.vertical, 8)
                        .background(ChmabaColor.surface, in: RoundedRectangle(cornerRadius: 12))
                    }

                    if let error {
                        Text(error)
                            .font(.system(size: 11))
                            .foregroundStyle(BadgeTone.red.foreground)
                    }

                    ChmabaButton(
                        text: saving ? "Saving…" : "Save budget",
                        variant: .primary,
                        size: .medium,
                        enabled: !saving,
                        fullWidth: true,
                        loading: saving
                    ) {
                        Task { await save() }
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

    private func save() async {
        saving = true
        error = nil
        let items = rows.map { row -> ExpenseBudgetItem in
            let raw = (values[row.categoryId] ?? "").trimmingCharacters(in: .whitespaces)
            return ExpenseBudgetItem(categoryId: row.categoryId, amount: raw.isEmpty ? "0" : raw)
        }
        do {
            let _: ExpenseBudgetReport = try await APIClient.shared.put(
                "expense-budgets",
                body: ExpenseBudgetSetRequest(month: month, items: items),
                as: ExpenseBudgetReport.self
            )
            onSaved()
        } catch let apiError as APIError {
            error = apiError.errorDescription
        } catch {
            self.error = "Could not save the budget."
        }
        saving = false
    }
}
