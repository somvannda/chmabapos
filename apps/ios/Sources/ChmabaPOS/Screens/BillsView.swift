import SwiftUI

/// Vendor bills: the payable list, aging summary, and paying a bill into the
/// expense ledger. Mirrors the web Bills page and Android `BillsScreen`.
struct BillsView: View {
    @EnvironmentObject private var session: Session

    let onBack: () -> Void

    private enum StatusTab: String, CaseIterable, Hashable {
        case open = "Open"
        case overdue = "Overdue"
        case all = "All"
        case paid = "Paid"
        case void = "Void"

        var apiStatus: String? {
            switch self {
            case .open, .overdue: return "open"
            case .all: return nil
            case .paid: return "paid"
            case .void: return "void"
            }
        }
    }

    @State private var bills: [SupplierBill] = []
    @State private var report: BillsDueReport?
    @State private var categories: [ExpenseCategory] = []
    @State private var tab: StatusTab = .open
    @State private var loading = true
    @State private var error: String?
    @State private var actionError: String?
    @State private var formTarget: BillFormTarget?
    @State private var payTarget: SupplierBill?
    @State private var actionTarget: SupplierBill?
    @State private var voidTarget: SupplierBill?

    private var currency: String { report?.currencyCode ?? session.currencyCode }

    var body: some View {
        VStack(spacing: 0) {
            appBar
            PageBody(topPadding: 2) { content }
        }
        .background(ChmabaColor.background)
        .task { await load() }
        .onChange(of: tab) { _, _ in Task { await load() } }
        .sheet(item: $formTarget) { target in
            BillFormSheet(
                bill: target.bill,
                categories: categories,
                currency: currency,
                onSaved: {
                    formTarget = nil
                    Task { await load() }
                },
                onCancel: { formTarget = nil }
            )
        }
        .sheet(item: $payTarget) { bill in
            PayBillSheet(
                bill: bill,
                currency: currency,
                onPaid: {
                    payTarget = nil
                    Task { await load() }
                },
                onCancel: { payTarget = nil }
            )
        }
        .confirmationDialog(
            actionTarget?.vendorName ?? "Bill",
            isPresented: Binding(
                get: { actionTarget != nil },
                set: { shown in if !shown { actionTarget = nil } }
            ),
            titleVisibility: .visible
        ) {
            if let bill = actionTarget, bill.isOpen {
                Button("Pay bill") {
                    actionTarget = nil
                    payTarget = bill
                }
                Button("Edit") {
                    actionTarget = nil
                    formTarget = .edit(bill)
                }
                Button("Void bill", role: .destructive) {
                    actionTarget = nil
                    voidTarget = bill
                }
            }
            Button("Cancel", role: .cancel) { actionTarget = nil }
        } message: {
            if let bill = actionTarget {
                Text("\(bill.invoiceNumber) · \(bill.categoryName) · due \(bill.dueOn) · \(money(bill.amountValue, code: bill.currencyCode))")
            }
        }
        .alert(
            "Void this bill?",
            isPresented: Binding(
                get: { voidTarget != nil },
                set: { shown in if !shown { voidTarget = nil } }
            )
        ) {
            Button("Void bill", role: .destructive) {
                if let bill = voidTarget {
                    voidTarget = nil
                    voidBill(bill)
                }
            }
            Button("Cancel", role: .cancel) { voidTarget = nil }
        } message: {
            if let bill = voidTarget {
                Text("\(bill.vendorName) · \(bill.invoiceNumber) will be removed from open bills and the due report. No expense is created.")
            }
        }
    }

    private var appBar: some View {
        AppBar(onBack: onBack) {
            HStack(alignment: .top) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Bills")
                        .font(.system(size: 20, weight: .heavy))
                        .tracking(-0.05)
                        .foregroundStyle(ChmabaColor.textPrimary)
                    Text("Vendor invoices, due dates and payments.")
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
        StatGrid(columns: 3) {
            StatTile(label: "Open", value: money(decimal(report?.totalOpen), code: currency),
                     detail: "\(report?.openCount ?? 0) unpaid", tone: .violet, compact: true)
            StatTile(label: "Overdue", value: money(decimal(report?.totalOverdue), code: currency),
                     detail: "\(report?.overdueCount ?? 0) late", tone: .yellow, compact: true)
            StatTile(label: "Due 30d", value: money(decimal(report?.totalDueSoon), code: currency),
                     detail: "\(report?.dueSoonCount ?? 0) coming", tone: .green, compact: true)
        }
        .padding(.bottom, 10)

        let buckets = report?.aging ?? []
        if !buckets.isEmpty {
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 8) {
                    ForEach(buckets) { bucket in
                        let overdue = bucket.label != "Current" && bucket.amountValue > 0
                        VStack(alignment: .leading, spacing: 2) {
                            Text(bucket.label.uppercased())
                                .font(.system(size: 8.5, weight: .bold))
                                .foregroundStyle(ChmabaColor.faint)
                            Text(money(bucket.amountValue, code: currency))
                                .font(.system(size: 12, weight: .heavy))
                                .foregroundStyle(overdue ? BadgeTone.red.foreground : ChmabaColor.textPrimary)
                                .lineLimit(1)
                            Text("\(bucket.count) bill\(bucket.count == 1 ? "" : "s")")
                                .font(.system(size: 9))
                                .foregroundStyle(ChmabaColor.faint)
                        }
                        .frame(width: 104, alignment: .leading)
                        .padding(.horizontal, 10)
                        .padding(.vertical, 9)
                        .background(overdue ? Color(hex: 0xFFF0EE) : ChmabaColor.surface, in: RoundedRectangle(cornerRadius: 12))
                    }
                }
            }
            .padding(.bottom, 10)
        }

        ChipRow(items: StatusTab.allCases, title: \.rawValue, selection: $tab, segmented: true)
            .padding(.bottom, 10)

        if let actionError {
            Text(actionError)
                .font(.system(size: 11))
                .foregroundStyle(BadgeTone.red.foreground)
                .padding(.bottom, 8)
        }

        if loading {
            noticeLine("Loading bills…")
        } else if let error {
            LoadStateNotice(message: error) { Task { await load() } }
                .frame(maxWidth: .infinity)
                .padding(.top, 20)
        } else if bills.isEmpty {
            noticeLine(tab == .open ? "No open bills. Record a bill to track its due date." : "No bills in this view.")
        } else {
            PanelList {
                ForEach(Array(bills.enumerated()), id: \.element.id) { index, bill in
                    ListRow(showsDivider: index < bills.count - 1) {
                        AnyView(
                            VStack(alignment: .leading, spacing: 2) {
                                Text(bill.vendorName)
                                    .font(.system(size: 12.5, weight: .bold))
                                    .foregroundStyle(ChmabaColor.textPrimary)
                                    .lineLimit(1)
                                Text(bill.summaryLine)
                                    .font(.system(size: 10))
                                    .foregroundStyle(ChmabaColor.faint)
                                    .lineLimit(1)
                                Text(billDateLine(bill))
                                    .font(.system(size: 10))
                                    .foregroundStyle(ChmabaColor.faint)
                                    .lineLimit(1)
                            }
                        )
                    } trailing: {
                        VStack(alignment: .trailing, spacing: 4) {
                            Text(money(bill.amountValue, code: bill.currencyCode))
                                .font(.system(size: 12.5, weight: .heavy))
                                .foregroundStyle(ChmabaColor.textPrimary)
                            ChmabaBadge(text: bill.statusLabel, tone: bill.billStatus.tone)
                        }
                    } action: {
                        if bill.isOpen { actionTarget = bill }
                    }
                }
            }
            noticeLine("Unpaid bills are accrued in profit & loss for the period they were issued.")
        }
    }

    private func billDateLine(_ bill: SupplierBill) -> String {
        switch bill.billStatus {
        case .paid: return "Paid \(bill.paidOn ?? "—")"
        case .void: return "Void"
        default: return "Issued \(bill.issuedOn) · due \(bill.dueOn)"
        }
    }

    private func noticeLine(_ text: String) -> some View {
        Text(text)
            .font(.system(size: 11))
            .foregroundStyle(ChmabaColor.faint)
            .padding(.top, 10)
    }

    private func decimal(_ raw: String?) -> Decimal { Decimal(string: raw ?? "0") ?? 0 }

    private func load() async {
        if bills.isEmpty { loading = true }
        error = nil
        var path = "supplier-bills"
        if let status = tab.apiStatus { path += "?status=\(status)" }
        do {
            var rows: [SupplierBill] = try await APIClient.shared.get(path, as: [SupplierBill].self)
            if tab == .overdue { rows = rows.filter { $0.isOverdue } }
            bills = rows
            report = try? await APIClient.shared.get("reports/bills-due", as: BillsDueReport.self)
            if categories.isEmpty {
                let fetched: [ExpenseCategory] = try await APIClient.shared.get("expense-categories", as: [ExpenseCategory].self)
                categories = fetched.filter { $0.isActive }
            }
            loading = false
        } catch let apiError as APIError {
            error = apiError.errorDescription
            loading = false
        } catch {
            self.error = "Could not load bills."
            loading = false
        }
    }

    private func voidBill(_ bill: SupplierBill) {
        Task {
            actionError = nil
            do {
                let _: SupplierBill = try await APIClient.shared.post(
                    "supplier-bills/\(bill.id)/void", body: EmptyBody(), as: SupplierBill.self
                )
                await load()
            } catch let apiError as APIError {
                actionError = apiError.errorDescription
            } catch {
                actionError = "Could not void the bill."
            }
        }
    }
}

// MARK: - Helpers

private enum BillFormTarget: Identifiable {
    case create
    case edit(SupplierBill)

    var id: String {
        switch self {
        case .create: return "create"
        case .edit(let bill): return bill.id
        }
    }

    var bill: SupplierBill? {
        if case .edit(let bill) = self { return bill }
        return nil
    }
}

private struct BillMenuOption: Identifiable {
    let id: String
    let label: String
}

private func parseBillDay(_ raw: String?) -> Date {
    guard let raw, !raw.isEmpty else { return Date() }
    let formatter = DateFormatter()
    formatter.dateFormat = "yyyy-MM-dd"
    formatter.locale = Locale(identifier: "en_US_POSIX")
    formatter.timeZone = TimeZone.current
    return formatter.date(from: raw) ?? Date()
}

private func formatBillDay(_ date: Date) -> String {
    let formatter = DateFormatter()
    formatter.dateFormat = "yyyy-MM-dd"
    formatter.locale = Locale(identifier: "en_US_POSIX")
    formatter.timeZone = TimeZone.current
    return formatter.string(from: date)
}

// MARK: - Form sheet

private struct BillFormSheet: View {
    let bill: SupplierBill?
    let categories: [ExpenseCategory]
    let currency: String
    let onSaved: () -> Void
    let onCancel: () -> Void

    @State private var vendorName: String
    @State private var invoiceNumber: String
    @State private var categoryId: String
    @State private var issuedOn: Date
    @State private var dueOn: Date
    @State private var amount: String
    @State private var taxAmount: String
    @State private var notes: String
    @State private var saving = false
    @State private var error: String?

    init(
        bill: SupplierBill?,
        categories: [ExpenseCategory],
        currency: String,
        onSaved: @escaping () -> Void,
        onCancel: @escaping () -> Void
    ) {
        self.bill = bill
        self.categories = categories
        self.currency = currency
        self.onSaved = onSaved
        self.onCancel = onCancel
        _vendorName = State(initialValue: bill?.vendorName ?? "")
        _invoiceNumber = State(initialValue: bill?.invoiceNumber ?? "")
        _categoryId = State(initialValue: bill?.categoryId ?? categories.first?.id ?? "")
        _issuedOn = State(initialValue: parseBillDay(bill?.issuedOn))
        _dueOn = State(initialValue: parseBillDay(bill?.dueOn))
        _amount = State(initialValue: bill?.amount ?? "")
        _taxAmount = State(initialValue: (bill?.taxAmount ?? "").isEmpty || bill?.taxAmount == "0.00" ? "" : (bill?.taxAmount ?? ""))
        _notes = State(initialValue: bill?.notes ?? "")
    }

    private var editing: Bool { bill != nil }
    private var canSave: Bool {
        guard !saving, !categoryId.isEmpty else { return false }
        guard !vendorName.trimmingCharacters(in: .whitespaces).isEmpty else { return false }
        guard !invoiceNumber.trimmingCharacters(in: .whitespaces).isEmpty else { return false }
        let parsed = Decimal(string: amount.trimmingCharacters(in: .whitespaces)) ?? 0
        return parsed > 0 && formatBillDay(issuedOn) <= formatBillDay(dueOn)
    }

    private var categoryName: String {
        categories.first(where: { $0.id == categoryId })?.name ?? "Choose"
    }

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                ChmabaButton(text: "Cancel", variant: .ghost, size: .small, action: onCancel)
                Spacer()
                Text(editing ? "Edit bill" : "Record a vendor bill")
                    .font(.system(size: 14, weight: .heavy))
                    .foregroundStyle(ChmabaColor.textPrimary)
                Spacer()
                ChmabaIconView(icon: .receipt, size: 16, color: ChmabaColor.purple)
                    .frame(width: 44, alignment: .trailing)
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)

            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    ChmabaField(label: "Vendor") {
                        TextField("Who the bill is from", text: $vendorName)
                            .font(.system(size: 13))
                    }
                    ChmabaField(label: "Invoice number") {
                        TextField("e.g. INV-0042", text: $invoiceNumber)
                            .font(.system(size: 13))
                            .textInputAutocapitalization(.characters)
                            .autocorrectionDisabled()
                    }
                    ChmabaField(label: "Category") {
                        Menu {
                            ForEach(categories.map { BillMenuOption(id: $0.id, label: $0.name) }) { option in
                                Button(option.label) { categoryId = option.id }
                            }
                        } label: {
                            HStack {
                                Text(categoryName)
                                    .font(.system(size: 13))
                                    .foregroundStyle(ChmabaColor.textPrimary)
                                Spacer()
                                ChmabaIconView(icon: .chevronDown, size: 12, color: ChmabaColor.muted)
                            }
                        }
                    }
                    ChmabaField(label: "Issued on") {
                        DatePicker("", selection: $issuedOn, displayedComponents: .date)
                            .labelsHidden()
                            .datePickerStyle(.compact)
                    }
                    ChmabaField(label: "Due on") {
                        DatePicker("", selection: $dueOn, displayedComponents: .date)
                            .labelsHidden()
                            .datePickerStyle(.compact)
                    }
                    ChmabaField(label: "Amount (\(currency))") {
                        TextField("0.00", text: $amount)
                            .font(.system(size: 13))
                            .keyboardType(.decimalPad)
                    }
                    ChmabaField(label: "Tax included") {
                        TextField("Optional", text: $taxAmount)
                            .font(.system(size: 13))
                            .keyboardType(.decimalPad)
                    }
                    ChmabaField(label: "Note") {
                        TextField("Optional", text: $notes)
                            .font(.system(size: 13))
                    }
                    if formatBillDay(issuedOn) > formatBillDay(dueOn) {
                        Text("The due date cannot be before the issue date.")
                            .font(.system(size: 11))
                            .foregroundStyle(BadgeTone.red.foreground)
                    }
                    if let error {
                        Text(error)
                            .font(.system(size: 11))
                            .lineSpacing(2)
                            .foregroundStyle(BadgeTone.red.foreground)
                    }
                    ChmabaButton(
                        text: saving ? "Saving…" : (editing ? "Save changes" : "Record bill"),
                        variant: .primary,
                        size: .medium,
                        enabled: canSave,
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
        guard canSave else { return }
        saving = true
        error = nil
        let trimmedAmount = amount.trimmingCharacters(in: .whitespaces)
        let trimmedTax = taxAmount.trimmingCharacters(in: .whitespaces)
        let payload = SupplierBillRequest(
            vendorName: vendorName.trimmingCharacters(in: .whitespacesAndNewlines),
            categoryId: categoryId,
            invoiceNumber: invoiceNumber.trimmingCharacters(in: .whitespacesAndNewlines),
            issuedOn: formatBillDay(issuedOn),
            dueOn: formatBillDay(dueOn),
            amount: trimmedAmount,
            taxAmount: trimmedTax.isEmpty ? "0" : trimmedTax,
            notes: notes.trimmingCharacters(in: .whitespacesAndNewlines)
        )
        if let tax = Decimal(string: trimmedTax.isEmpty ? "0" : trimmedTax),
           let total = Decimal(string: trimmedAmount),
           tax > total {
            error = "Tax cannot be greater than the amount."
            saving = false
            return
        }
        do {
            if let bill {
                let _: SupplierBill = try await APIClient.shared.patch(
                    "supplier-bills/\(bill.id)", body: payload, as: SupplierBill.self
                )
            } else {
                let _: SupplierBill = try await APIClient.shared.post(
                    "supplier-bills", body: payload, as: SupplierBill.self
                )
            }
            onSaved()
        } catch let apiError as APIError {
            if case .http(let status, _) = apiError, status == 403 {
                error = "Your role cannot record bills in this workspace."
            } else {
                error = apiError.errorDescription
            }
        } catch {
            self.error = "Could not save the bill."
        }
        saving = false
    }
}

// MARK: - Pay sheet

private struct PayBillSheet: View {
    let bill: SupplierBill
    let currency: String
    let onPaid: () -> Void
    let onCancel: () -> Void

    @State private var paidOn: Date = Date()
    @State private var method = "cash"
    @State private var reference: String
    @State private var saving = false
    @State private var error: String?

    private let methods: [BillMenuOption] = [
        BillMenuOption(id: "cash", label: "Cash"),
        BillMenuOption(id: "khqr", label: "KHQR"),
        BillMenuOption(id: "bank", label: "Bank"),
        BillMenuOption(id: "card", label: "Card"),
        BillMenuOption(id: "other", label: "Other"),
    ]

    init(bill: SupplierBill, currency: String, onPaid: @escaping () -> Void, onCancel: @escaping () -> Void) {
        self.bill = bill
        self.currency = currency
        self.onPaid = onPaid
        self.onCancel = onCancel
        _reference = State(initialValue: bill.invoiceNumber)
    }

    private var methodLabel: String {
        methods.first(where: { $0.id == method })?.label ?? "Cash"
    }

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                ChmabaButton(text: "Cancel", variant: .ghost, size: .small, action: onCancel)
                Spacer()
                Text("Pay bill")
                    .font(.system(size: 14, weight: .heavy))
                    .foregroundStyle(ChmabaColor.textPrimary)
                Spacer()
                ChmabaIconView(icon: .banknote, size: 16, color: ChmabaColor.purple)
                    .frame(width: 44, alignment: .trailing)
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)

            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    POSPanel(soft: true) {
                        HStack {
                            Text(bill.vendorName)
                                .font(.system(size: 12, weight: .bold))
                                .foregroundStyle(ChmabaColor.textPrimary)
                            Spacer()
                            Text(money(bill.amountValue, code: currency))
                                .font(.system(size: 13, weight: .heavy))
                                .foregroundStyle(ChmabaColor.textPrimary)
                        }
                        Text("\(bill.invoiceNumber) · \(bill.categoryName) · due \(bill.dueOn)")
                            .font(.system(size: 10.5))
                            .foregroundStyle(ChmabaColor.muted)
                            .padding(.top, 4)
                    }
                    ChmabaField(label: "Paid on") {
                        DatePicker("", selection: $paidOn, displayedComponents: .date)
                            .labelsHidden()
                            .datePickerStyle(.compact)
                    }
                    ChmabaField(label: "Payment method") {
                        Menu {
                            ForEach(methods) { option in
                                Button(option.label) { method = option.id }
                            }
                        } label: {
                            HStack {
                                Text(methodLabel)
                                    .font(.system(size: 13))
                                    .foregroundStyle(ChmabaColor.textPrimary)
                                Spacer()
                                ChmabaIconView(icon: .chevronDown, size: 12, color: ChmabaColor.muted)
                            }
                        }
                    }
                    ChmabaField(label: "Reference") {
                        TextField("Optional", text: $reference)
                            .font(.system(size: 13))
                    }
                    Text("This creates one posted expense dated on the bill's issue date, replacing the accrued bill in that period. Cash flow sees the payment on this date.")
                        .font(.system(size: 10.5))
                        .lineSpacing(2)
                        .foregroundStyle(ChmabaColor.violet)
                        .padding(.horizontal, 12)
                        .padding(.vertical, 10)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .background(ChmabaColor.lavender, in: RoundedRectangle(cornerRadius: 12))
                    if let error {
                        Text(error)
                            .font(.system(size: 11))
                            .foregroundStyle(BadgeTone.red.foreground)
                    }
                    ChmabaButton(
                        text: saving ? "Paying…" : "Pay bill",
                        variant: .primary,
                        size: .medium,
                        enabled: !saving,
                        fullWidth: true,
                        loading: saving
                    ) {
                        Task { await pay() }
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

    private func pay() async {
        saving = true
        error = nil
        let trimmedReference = reference.trimmingCharacters(in: .whitespacesAndNewlines)
        let payload = SupplierBillPayRequest(
            paidOn: formatBillDay(paidOn),
            paymentMethod: method,
            reference: trimmedReference.isEmpty ? nil : trimmedReference
        )
        do {
            let _: SupplierBill = try await APIClient.shared.post(
                "supplier-bills/\(bill.id)/pay", body: payload, as: SupplierBill.self
            )
            onPaid()
        } catch let apiError as APIError {
            error = apiError.errorDescription
        } catch {
            self.error = "Could not pay the bill."
        }
        saving = false
    }
}
