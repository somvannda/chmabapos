import SwiftUI

/// Purchasing, ported from `data-screen="purchasing"` in
/// apps/android/prototype/mobile-ui.html, reading `GET /purchases`.
///
/// Two deviations from the prototype, both because the payload does not support it:
///
///   - The prototype's filter chips are Open / Partial / Received. The Android client
///     uses five (All, Open, Partial, Received, Draft) so a draft is reachable; same
///     here.
///   - The prototype shows a "Reorder suggestions" card. Nothing supplies it -- the
///     Android client keeps the card hidden until an endpoint exists. Same here: it is
///     omitted rather than filled with invented rows.
struct PurchasingView: View {
    @EnvironmentObject private var session: Session

    let onBack: () -> Void

    enum StatusFilter: String, CaseIterable, Hashable {
        case all = "All"
        case open = "Open"
        case partial = "Partial"
        case received = "Received"
        case draft = "Draft"

        func matches(_ status: String) -> Bool {
            switch self {
            case .all: return true
            case .open: return status.lowercased() == "open" || status.lowercased() == "ordered"
            // The API writes "partially_received"; the old filter knew only "partial".
            case .partial: return ["partial", "partially_received"].contains(status.lowercased())
            case .received: return status.lowercased() == "received"
            case .draft: return status.lowercased() == "draft"
            }
        }
    }

    @State private var orders: [PurchaseOrder] = []
    @State private var loading = true
    @State private var error: String?
    @State private var filter: StatusFilter = .all
    /// The order whose detail is open, held by id so the sheet follows a refreshed list.
    @State private var selectedOrderId: String?

    private var visible: [PurchaseOrder] {
        orders.filter { filter.matches($0.status) }
    }

    private var selectedOrder: PurchaseOrder? {
        guard let id = selectedOrderId else { return nil }
        return orders.first { $0.id == id }
    }

    private var detailPresented: Binding<Bool> {
        Binding(
            get: { selectedOrder != nil },
            set: { shown in if !shown { selectedOrderId = nil } }
        )
    }

    private func count(_ filter: StatusFilter) -> Int {
        orders.filter { filter.matches($0.status) }.count
    }

    var body: some View {
        VStack(spacing: 0) {
            appBar
            PageBody(topPadding: 2) { content }
        }
        .background(ChmabaColor.background)
        .task { await load() }
        .sheet(isPresented: detailPresented) {
            if let order = selectedOrder {
                PurchaseOrderDetailSheet(
                    order: order,
                    currencyCode: session.currencyCode,
                    onChanged: { Task { await load() } },
                    onClose: { selectedOrderId = nil }
                )
            }
        }
    }

    private var appBar: some View {
        AppBar(onBack: onBack) {
            HStack(alignment: .top) {
                VStack(alignment: .leading, spacing: 2) {
                    Text("Purchasing")
                        .font(.system(size: 20, weight: .heavy))
                        .tracking(-0.05)
                        .foregroundStyle(ChmabaColor.textPrimary)
                    Text("Purchase orders and receiving.")
                        .font(.system(size: 11))
                        .foregroundStyle(ChmabaColor.muted)
                }
                Spacer()
                ChmabaButton(text: "New PO", variant: .primary, size: .small, leadingIcon: .plus) {
                    // TODO: create-PO flow (POST /purchases), which needs a supplier
                    // and at least one line plus a variant where the product has them.
                }
            }
        }
    }

    @ViewBuilder
    private var content: some View {
        StatGrid(columns: 3) {
            StatTile(label: "Open", value: "\(count(.open))", tone: .yellow, compact: true)
            StatTile(label: "Received", value: "\(count(.received))", tone: .green, compact: true)
            StatTile(label: "Draft", value: "\(count(.draft))", tone: .violet, compact: true)
        }

        if loading {
            noticeLine("Loading purchase orders…")
        } else if let error {
            LoadStateNotice(message: error) { Task { await load() } }
                .frame(maxWidth: .infinity)
                .padding(.top, 20)
        } else if orders.isEmpty {
            noticeLine("No purchase orders yet.")
        } else {
            ChipRow(items: StatusFilter.allCases, title: \.rawValue, selection: $filter, segmented: false)
                .padding(.top, 12)
                .padding(.bottom, 12)

            PanelList {
                let rows = visible
                if rows.isEmpty {
                    noticeLine("No purchase orders in this view.").padding(16)
                } else {
                    ForEach(Array(rows.enumerated()), id: \.element.id) { index, order in
                        ListRow(showsDivider: index < rows.count - 1) {
                            AnyView(
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(order.poNumber)
                                        .font(.system(size: 12, weight: .heavy))
                                        .foregroundStyle(ChmabaColor.textPrimary)
                                        .lineLimit(1)
                                    Text("\(order.supplier ?? "No supplier") · \(order.lineCount) line\(order.lineCount == 1 ? "" : "s") · \(order.dateLabel)")
                                        .font(.system(size: 10))
                                        .foregroundStyle(ChmabaColor.faint)
                                        .lineLimit(1)
                                }
                            )
                        } trailing: {
                            VStack(alignment: .trailing, spacing: 4) {
                                // Derivable here, unlike the Android client which shows
                                // "—": each line carries a unit cost.
                                if let total = order.computedTotal {
                                    Text(money(total, code: session.currencyCode))
                                        .font(.system(size: 12, weight: .heavy))
                                        .foregroundStyle(ChmabaColor.textPrimary)
                                } else {
                                    Text("—")
                                        .font(.system(size: 12, weight: .heavy))
                                        .foregroundStyle(ChmabaColor.faint)
                                }
                                ChmabaBadge(text: order.displayStatus, tone: order.badgeTone)
                            }
                        } action: {
                            selectedOrderId = order.id
                        }
                    }
                }
            }
        }
    }

    private func noticeLine(_ text: String) -> some View {
        Text(text)
            .font(.system(size: 11))
            .foregroundStyle(ChmabaColor.faint)
            .padding(.top, 10)
    }

    private func load() async {
        if orders.isEmpty { loading = true }
        error = nil
        do {
            orders = try await APIClient.shared.get("purchases?limit=50", as: [PurchaseOrder].self)
            loading = false
        } catch let apiError as APIError {
            error = apiError.errorDescription
            loading = false
        } catch {
            self.error = "Could not load purchases."
            loading = false
        }
    }
}

/// A purchase order's lines and what arrived, with a cost correction for any received line and
/// an inline editor for open orders (supplier, note, ordered quantities and unreceived costs).
///
/// The received unit cost is the basis the margin report freezes onto a sale, so it can be
/// restated here against `PATCH /purchases/{id}/lines/cost` - the same correction the web and
/// Android clients offer. Units already sold keep the cost their sale was posted with
/// (server-enforced), and the sheet says so when the server reports them.
private struct EditablePurchaseLine: Identifiable {
    let id: String
    let productId: String
    let variantId: String?
    let name: String
    let variantName: String?
    var quantity: String
    var unitCost: String
    var sellingPrice: String
    let receivedQuantity: Double
}

private struct PurchaseOrderDetailSheet: View {
    @State private var order: PurchaseOrder
    let currencyCode: String
    let onChanged: () -> Void
    let onClose: () -> Void

    @State private var lines: [PurchaseLine]
    /// The product|variant key of the line whose cost is being edited.
    @State private var editingKey: String?
    @State private var costDraft = ""
    @State private var savingKey: String?
    @State private var error: String?
    @State private var notice: String?

    @State private var editing = false
    @State private var editSupplierId: String?
    @State private var editNote = ""
    @State private var editLines: [EditablePurchaseLine] = []
    @State private var editSuppliers: [Supplier] = []
    @State private var editSaving = false
    @State private var editError: String?

    init(
        order: PurchaseOrder,
        currencyCode: String,
        onChanged: @escaping () -> Void,
        onClose: @escaping () -> Void
    ) {
        self.currencyCode = currencyCode
        self.onChanged = onChanged
        self.onClose = onClose
        _order = State(initialValue: order)
        _lines = State(initialValue: order.items)
    }

    private var canEdit: Bool {
        ["ordered", "partially_received"].contains(order.status.lowercased())
    }

    private func lineKey(_ line: PurchaseLine) -> String {
        (line.productId ?? "") + "|" + (line.variantId ?? "")
    }

    var body: some View {
        Group {
            if editing {
                editView
            } else {
                detailView
            }
        }
        .padding(20)
        .presentationDetents([.medium, .large])
        .presentationDragIndicator(.visible)
    }

    private var detailView: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(alignment: .top) {
                VStack(alignment: .leading, spacing: 2) {
                    Text(order.poNumber)
                        .font(.system(size: 16, weight: .heavy))
                        .foregroundStyle(ChmabaColor.textPrimary)
                    Text("\(order.supplier ?? "No supplier") - \(order.dateLabel)")
                        .font(.system(size: 11))
                        .foregroundStyle(ChmabaColor.muted)
                }
                Spacer(minLength: 0)
                ChmabaBadge(text: order.displayStatus, tone: order.badgeTone)
            }

            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    ForEach(Array(lines.enumerated()), id: \.offset) { _, line in
                        lineRow(line)
                    }
                }
                .padding(.top, 14)
            }

            if canEdit {
                ChmabaButton(
                    text: "Edit order",
                    variant: .outline,
                    size: .small,
                    fullWidth: true,
                    enabled: savingKey == nil
                ) {
                    beginEditing()
                }
                .padding(.top, 8)
            }

            if let notice {
                Text(notice)
                    .font(.system(size: 11))
                    .foregroundStyle(BadgeTone.green.foreground)
                    .fixedSize(horizontal: false, vertical: true)
                    .padding(.top, 8)
            }
            if let error {
                Text(error)
                    .font(.system(size: 11))
                    .foregroundStyle(BadgeTone.red.foreground)
                    .fixedSize(horizontal: false, vertical: true)
                    .padding(.top, 8)
            }

            ChmabaButton(text: "Close", variant: .outline, size: .medium, fullWidth: true) {
                onClose()
            }
            .padding(.top, 14)
        }
    }

    private var editView: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text("Edit \(order.poNumber)")
                .font(.system(size: 16, weight: .heavy))
                .foregroundStyle(ChmabaColor.textPrimary)
            Text("Change the supplier, note or lines before receiving. Received units keep their quantity; correct their cost from the order detail after saving.")
                .font(.system(size: 11))
                .foregroundStyle(ChmabaColor.muted)
                .fixedSize(horizontal: false, vertical: true)
                .padding(.top, 4)

            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    Text("Supplier")
                        .font(.system(size: 11, weight: .bold))
                        .foregroundStyle(ChmabaColor.muted)
                    Picker(
                        "Supplier",
                        selection: Binding(
                            get: { editSupplierId ?? "" },
                            set: { editSupplierId = $0.isEmpty ? nil : $0 }
                        )
                    ) {
                        Text("No supplier").tag("")
                        ForEach(editSuppliers) { supplier in
                            Text(supplier.name + (supplier.isActive ? "" : " (inactive)"))
                                .tag(supplier.id)
                        }
                        if let current = editSupplierId, !editSuppliers.contains(where: { $0.id == current }) {
                            Text(order.supplier ?? "Current supplier").tag(current)
                        }
                    }
                    .pickerStyle(.menu)
                    .tint(ChmabaColor.textPrimary)

                    Text("Note")
                        .font(.system(size: 11, weight: .bold))
                        .foregroundStyle(ChmabaColor.muted)
                    TextField("Note (optional)", text: $editNote)
                    .font(.system(size: 13))
                    .padding(.horizontal, 12)
                    .frame(height: 40)
                    .background(ChmabaColor.surface, in: RoundedRectangle(cornerRadius: 12))
                    .overlay {
                        RoundedRectangle(cornerRadius: 12)
                            .strokeBorder(ChmabaColor.border, lineWidth: 1)
                    }
                    .disabled(editSaving)

                    ForEach($editLines) { lineBinding in
                        let line = lineBinding.wrappedValue
                        VStack(alignment: .leading, spacing: 6) {
                            Text(line.name + (line.variantName.map { " - \($0)" } ?? ""))
                                .font(.system(size: 12.5, weight: .bold))
                                .foregroundStyle(ChmabaColor.textPrimary)
                            if line.receivedQuantity > 0 {
                                Text("\(Self.unitsText(line.receivedQuantity)) already received - cost is corrected from the order detail")
                                    .font(.system(size: 10))
                                    .foregroundStyle(ChmabaColor.faint)
                                    .fixedSize(horizontal: false, vertical: true)
                            }
                            TextField("Ordered quantity", text: lineBinding.quantity)
                            .keyboardType(.decimalPad)
                            .font(.system(size: 13))
                            .padding(.horizontal, 12)
                            .frame(height: 40)
                            .background(ChmabaColor.surface, in: RoundedRectangle(cornerRadius: 12))
                            .overlay {
                                RoundedRectangle(cornerRadius: 12)
                                    .strokeBorder(ChmabaColor.border, lineWidth: 1)
                            }
                            .disabled(editSaving)

                            TextField("Unit cost", text: lineBinding.unitCost)
                            .keyboardType(.decimalPad)
                            .font(.system(size: 13))
                            .padding(.horizontal, 12)
                            .frame(height: 40)
                            .background(ChmabaColor.surface, in: RoundedRectangle(cornerRadius: 12))
                            .overlay {
                                RoundedRectangle(cornerRadius: 12)
                                    .strokeBorder(ChmabaColor.border, lineWidth: 1)
                            }
                            .disabled(line.receivedQuantity > 0 || editSaving)

                            TextField("Selling price (optional)", text: lineBinding.sellingPrice)
                            .keyboardType(.decimalPad)
                            .font(.system(size: 13))
                            .padding(.horizontal, 12)
                            .frame(height: 40)
                            .background(ChmabaColor.surface, in: RoundedRectangle(cornerRadius: 12))
                            .overlay {
                                RoundedRectangle(cornerRadius: 12)
                                    .strokeBorder(ChmabaColor.border, lineWidth: 1)
                            }
                            .disabled(line.receivedQuantity > 0 || editSaving)
                        }
                        .padding(12)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .background(ChmabaColor.backgroundAlt, in: RoundedRectangle(cornerRadius: 12))
                    }

                    if let problem = editProblem {
                        Text(problem)
                            .font(.system(size: 11))
                            .foregroundStyle(BadgeTone.red.foreground)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                    if let editError {
                        Text(editError)
                            .font(.system(size: 11))
                            .foregroundStyle(BadgeTone.red.foreground)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
                .padding(.top, 12)
            }

            HStack(spacing: 8) {
                ChmabaButton(text: "Cancel", variant: .outline, size: .medium, enabled: !editSaving) {
                    editing = false
                    editError = nil
                }
                ChmabaButton(
                    text: editSaving ? "Saving..." : "Save changes",
                    variant: .primary,
                    size: .medium,
                    enabled: editProblem == nil && !editSaving,
                    loading: editSaving
                ) {
                    Task { await saveEdit() }
                }
            }
            .padding(.top, 14)
        }
    }

    private var editProblem: String? {
        if editLines.isEmpty { return "An order needs at least one line." }
        for line in editLines {
            let text = line.quantity.trimmingCharacters(in: .whitespaces)
            guard let quantity = Int(text), quantity > 0 else {
                return "Enter a whole quantity for \(line.name)."
            }
            if Double(quantity) < line.receivedQuantity {
                return "\(line.name) cannot be less than the \(Int(line.receivedQuantity)) already received."
            }
            let cost = line.unitCost.trimmingCharacters(in: .whitespaces)
            if !cost.isEmpty, let problem = Self.unitCostProblem(cost) {
                return problem
            }
            let selling = line.sellingPrice.trimmingCharacters(in: .whitespaces)
            if !selling.isEmpty, let problem = Self.unitCostProblem(selling) {
                return "Selling price: \(problem)"
            }
        }
        return nil
    }

    private func beginEditing() {
        editSupplierId = order.supplierId
        editNote = order.note ?? ""
        editLines = lines.map { line in
            EditablePurchaseLine(
                id: lineKey(line),
                productId: line.productId ?? "",
                variantId: line.variantId,
                name: line.productName ?? line.sku ?? "Item",
                variantName: line.variantName,
                quantity: String(line.quantity),
                unitCost: line.unitCost ?? "",
                sellingPrice: line.sellingPrice ?? "",
                receivedQuantity: line.receivedUnits
            )
        }
        editSuppliers = []
        editError = nil
        editing = true
        Task {
            if let rows = try? await APIClient.shared.get("suppliers", as: [Supplier].self) {
                editSuppliers = rows
            }
        }
    }

    @MainActor
    private func saveEdit() async {
        guard editProblem == nil else { return }
        editSaving = true
        editError = nil
        notice = nil
        let items = editLines.map { line in
            let quantity = Int(line.quantity.trimmingCharacters(in: .whitespaces)) ?? 0
            let cost = line.unitCost.trimmingCharacters(in: .whitespaces)
            let selling = line.sellingPrice.trimmingCharacters(in: .whitespaces)
            return PurchaseOrderUpdateItemRequest(
                productId: line.productId,
                variantId: line.variantId,
                quantity: quantity,
                unitCost: cost.isEmpty ? nil : cost,
                sellingPrice: selling.isEmpty ? nil : selling
            )
        }
        let trimmedNote = editNote.trimmingCharacters(in: .whitespaces)
        do {
            let updated = try await APIClient.shared.patch(
                "purchases/\(order.id)",
                body: PurchaseOrderUpdateRequest(
                    supplierId: editSupplierId,
                    note: trimmedNote.isEmpty ? nil : trimmedNote,
                    items: items
                ),
                as: PurchaseOrder.self
            )
            order = updated
            lines = updated.items
            editing = false
            notice = "Order updated."
            onChanged()
        } catch let apiError as APIError {
            editError = apiError.errorDescription
        } catch {
            editError = "Could not update the purchase order."
        }
        editSaving = false
    }

    private func lineRow(_ line: PurchaseLine) -> some View {
        let key = lineKey(line)
        return VStack(alignment: .leading, spacing: 4) {
            Text(line.displayName)
                .font(.system(size: 12.5, weight: .bold))
                .foregroundStyle(ChmabaColor.textPrimary)
            Text(Self.summary(line, currencyCode: currencyCode))
                .font(.system(size: 10))
                .foregroundStyle(ChmabaColor.faint)
            if line.canCorrectCost {
                if editingKey == key {
                    costEditor(line, key: key)
                } else {
                    ChmabaButton(
                        text: displayCost(line.unitCost).map { "Correct cost - \($0)" } ?? "Set cost",
                        variant: .outline,
                        size: .small,
                        enabled: savingKey == nil
                    ) {
                        costDraft = line.unitCost ?? ""
                        error = nil
                        notice = nil
                        editingKey = key
                    }
                }
            }
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(ChmabaColor.backgroundAlt, in: RoundedRectangle(cornerRadius: 12))
    }

    private func costEditor(_ line: PurchaseLine, key: String) -> some View {
        let problem = Self.unitCostProblem(costDraft)
        return VStack(alignment: .leading, spacing: 8) {
            TextField("Corrected unit cost", text: $costDraft)
                .font(.system(size: 13))
                .keyboardType(.decimalPad)
                .padding(.horizontal, 12)
                .frame(height: 40)
                .background(ChmabaColor.surface, in: RoundedRectangle(cornerRadius: 12))
                .overlay {
                    RoundedRectangle(cornerRadius: 12)
                        .strokeBorder(ChmabaColor.border, lineWidth: 1)
                }
                .disabled(savingKey != nil)
            if let problem {
                Text(problem)
                    .font(.system(size: 10.5))
                    .foregroundStyle(BadgeTone.red.foreground)
                    .fixedSize(horizontal: false, vertical: true)
            }
            HStack(spacing: 8) {
                ChmabaButton(
                    text: savingKey == key ? "Saving..." : "Save cost",
                    variant: .primary,
                    size: .small,
                    enabled: problem == nil && savingKey == nil,
                    loading: savingKey == key
                ) {
                    Task { await saveCost(line) }
                }
                ChmabaButton(text: "Cancel", variant: .outline, size: .small, enabled: savingKey == nil) {
                    editingKey = nil
                    error = nil
                }
            }
        }
    }

    private func displayCost(_ raw: String?) -> String? {
        guard let raw, let amount = Decimal(string: raw) else { return nil }
        return money(amount, code: currencyCode)
    }

    /// "1 ordered - 1 received - $1,480.14 each - LAP-1", omitting what the order did not record.
    private static func summary(_ line: PurchaseLine, currencyCode: String) -> String {
        var parts = ["\(line.quantity) ordered"]
        if line.receivedUnits > 0 {
            parts.append("\(unitsText(line.receivedUnits)) received")
        }
        if let raw = line.unitCost, !raw.isEmpty, let amount = Decimal(string: raw) {
            parts.append("\(money(amount, code: currencyCode)) each")
        }
        if let raw = line.sellingPrice, !raw.isEmpty, let amount = Decimal(string: raw) {
            parts.append("sells \(money(amount, code: currencyCode))")
        }
        if let sku = line.sku, !sku.isEmpty {
            parts.append(sku)
        }
        return parts.joined(separator: " - ")
    }

    private static func unitsText(_ value: Double) -> String {
        value == value.rounded() ? String(Int(value)) : String(format: "%.3f", value)
    }

    /// Why a corrected unit cost cannot be sent, or nil when it can.
    ///
    /// Unlike the order form, a correction is never "no cost": it restates a figure the stock
    /// already carries, so an empty field is refused rather than accepted.
    static func unitCostProblem(_ value: String) -> String? {
        let trimmed = value.trimmingCharacters(in: .whitespaces)
        if trimmed.isEmpty { return "Enter the corrected unit cost." }
        guard let number = Double(trimmed) else { return "The unit cost has to be a number." }
        if number < 0 { return "A unit cost cannot be negative." }
        if trimmed.rangeOfCharacter(from: CharacterSet(charactersIn: "0123456789.").inverted) != nil {
            return "The unit cost has to be a number."
        }
        let parts = trimmed.split(separator: ".", omittingEmptySubsequences: false)
        if parts.count > 2 || (parts.count == 2 && parts[1].count > 2) {
            return "Use at most two decimal places."
        }
        return nil
    }

    private func saveCost(_ line: PurchaseLine) async {
        guard let productId = line.productId, !productId.isEmpty else { return }
        let key = lineKey(line)
        savingKey = key
        error = nil
        notice = nil
        do {
            let result = try await APIClient.shared.patch(
                "purchases/\(order.id)/lines/cost",
                body: PurchaseLineCostRequest(
                    productId: productId,
                    variantId: line.variantId,
                    unitCost: costDraft.trimmingCharacters(in: .whitespaces)
                ),
                as: PurchaseLineCostResult.self
            )
            lines = result.items
            editingKey = nil
            notice = result.unitsSold > 0
                ? "Cost corrected. \(result.unitsSold) sold unit\(result.unitsSold == 1 ? "" : "s") keep the cost the sale was posted with."
                : "Cost corrected."
            onChanged()
        } catch let apiError as APIError {
            error = apiError.errorDescription
        } catch {
            self.error = "Could not correct the unit cost."
        }
        savingKey = nil
    }
}
