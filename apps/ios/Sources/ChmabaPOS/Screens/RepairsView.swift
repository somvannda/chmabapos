import CoreImage
import SwiftUI
import UIKit

/// Repair orders: intake → quote → customer approval → repair → ready → collect.
/// Mirrors the web Repairs page and the Android `RepairsScreen`.
struct RepairsView: View {
    @EnvironmentObject private var session: Session

    let onBack: () -> Void

    @State private var jobs: [RepairOrder] = []
    @State private var loading = true
    @State private var error: String?
    @State private var filter: String?
    @State private var activeJob: RepairOrder?
    @State private var creating = false

    private let filters: [String?] = [nil, "intake", "quoted", "approved", "in_progress", "ready", "collected"]

    private var visible: [RepairOrder] {
        guard let filter else { return jobs }
        return jobs.filter { $0.status == filter }
    }

    var body: some View {
        VStack(spacing: 0) {
            AppBar(onBack: onBack) {
                HStack(alignment: .top) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Repairs")
                            .font(.system(size: 20, weight: .heavy))
                            .tracking(-0.05)
                            .foregroundStyle(ChmabaColor.textPrimary)
                        Text("Intake, quote, repair and collection.")
                            .font(.system(size: 11))
                            .foregroundStyle(ChmabaColor.muted)
                    }
                    Spacer()
                    ChmabaButton(
                        text: "New",
                        variant: .primary,
                        size: .small,
                        leadingIcon: .plus
                    ) {
                        creating = true
                    }
                }
            }
            PageBody(topPadding: 2) {
                VStack(alignment: .leading, spacing: 10) {
                    ChipRow(
                        items: filters,
                        title: { value in
                            guard let value else { return "All \(jobs.count)" }
                            let count = jobs.filter { $0.status == value }.count
                            return "\(repairStatusLabel(value)) \(count)"
                        },
                        selection: $filter
                    )
                    if loading && jobs.isEmpty {
                        ProgressView()
                            .frame(maxWidth: .infinity)
                            .padding(.top, 40)
                    } else if let error {
                        LoadStateNotice(message: error) {
                            Task { await load() }
                        }
                    } else if visible.isEmpty {
                        Text(jobs.isEmpty
                            ? "No repair orders yet."
                            : "No repairs in \(repairStatusLabel(filter ?? "").lowercased()).")
                            .font(.system(size: 12))
                            .foregroundStyle(ChmabaColor.muted)
                            .padding(.top, 24)
                    } else {
                        VStack(spacing: 8) {
                            ForEach(visible) { job in
                                Button {
                                    activeJob = job
                                } label: {
                                    RepairJobCard(job: job, currency: session.currencyCode)
                                }
                                .buttonStyle(.plain)
                            }
                        }
                    }
                }
            }
        }
        .background(ChmabaColor.background)
        .task { await load() }
        .sheet(isPresented: $creating) {
            NewRepairSheet {
                Task { await load() }
            }
        }
        .sheet(item: $activeJob) { job in
            RepairJobSheet(job: job) { updated in
                activeJob = updated
                Task { await load() }
            }
            .environmentObject(session)
        }
    }

    private func load() async {
        if jobs.isEmpty { loading = true }
        error = nil
        do {
            jobs = try await RepairsAPI.list()
        } catch let apiError as APIError {
            error = apiError.errorDescription
        } catch {
            self.error = "Could not load repair orders."
        }
        loading = false
    }
}

private struct RepairJobCard: View {
    let job: RepairOrder
    let currency: String

    var body: some View {
        VStack(alignment: .leading, spacing: 4) {
            HStack {
                Text(job.jobNumber)
                    .font(.system(size: 13, weight: .heavy))
                    .foregroundStyle(ChmabaColor.textPrimary)
                Spacer()
                ChmabaBadge(text: repairStatusLabel(job.status), tone: repairStatusTone(job.status))
            }
            Text(job.deviceDescription)
                .font(.system(size: 12, weight: .semibold))
                .foregroundStyle(ChmabaColor.grey700)
            Text(job.issue)
                .font(.system(size: 11))
                .foregroundStyle(ChmabaColor.muted)
                .lineLimit(2)
            HStack {
                Text(job.customerName ?? "Walk-in")
                    .font(.system(size: 11))
                    .foregroundStyle(ChmabaColor.muted)
                Spacer()
                Text(job.quoteTotal.map { money(Decimal(string: $0) ?? 0, code: currency) } ?? "No quote")
                    .font(.system(size: 12, weight: .heavy))
                    .foregroundStyle(ChmabaColor.grey700)
            }
        }
        .padding(12)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(ChmabaColor.surface, in: RoundedRectangle(cornerRadius: 14))
    }
}

private struct NewRepairSheet: View {
    let onCreated: () -> Void

    @Environment(\.dismiss) private var dismiss
    @State private var device = ""
    @State private var issue = ""
    @State private var serial = ""
    @State private var saving = false
    @State private var error: String?

    private var canSave: Bool {
        !saving
            && !device.trimmingCharacters(in: .whitespaces).isEmpty
            && !issue.trimmingCharacters(in: .whitespaces).isEmpty
    }

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                ChmabaButton(text: "Cancel", variant: .ghost, size: .small) { dismiss() }
                Spacer()
                Text("New repair order")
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
                    ChmabaField(label: "Device") {
                        TextField("e.g. MacBook Pro 14\"", text: $device)
                    }
                    ChmabaField(label: "Reported issue") {
                        TextField("e.g. No power", text: $issue)
                    }
                    ChmabaField(label: "Serial number (optional)") {
                        TextField("If printed on the unit", text: $serial)
                    }
                    if let error {
                        Text(error)
                            .font(.system(size: 11))
                            .foregroundStyle(BadgeTone.red.foreground)
                    }
                    ChmabaButton(
                        text: saving ? "Opening..." : "Open repair order",
                        variant: .primary,
                        size: .medium,
                        enabled: canSave,
                        fullWidth: true
                    ) {
                        Task { await create() }
                    }
                }
                .padding(16)
            }
        }
        .background(ChmabaColor.background)
    }

    private func create() async {
        saving = true
        error = nil
        do {
            let trimmed = serial.trimmingCharacters(in: .whitespaces)
            _ = try await RepairsAPI.create(
                device: device.trimmingCharacters(in: .whitespaces),
                issue: issue.trimmingCharacters(in: .whitespaces),
                serial: trimmed.isEmpty ? nil : trimmed
            )
            onCreated()
            dismiss()
        } catch let apiError as APIError {
            error = apiError.errorDescription
        } catch {
            self.error = "Could not open the repair order."
        }
        saving = false
    }
}

private struct RepairJobSheet: View {
    let onChanged: (RepairOrder) -> Void

    @EnvironmentObject private var session: Session
    @Environment(\.dismiss) private var dismiss
    @State private var job: RepairOrder
    @State private var products: [ProductRead] = []
    @State private var busy = false
    @State private var error: String?

    @State private var kind = "labour"
    @State private var descriptionText = ""
    @State private var quantity = "1"
    @State private var unitPrice = ""
    @State private var partProductId: UUID?
    @State private var serialNumber = ""
    @State private var labourProductId: UUID?
    @State private var paymentMethod = "cash"
    @State private var pendingOrderId: String?
    @State private var pendingInvoice: Order?

    init(job: RepairOrder, onChanged: @escaping (RepairOrder) -> Void) {
        self.onChanged = onChanged
        _job = State(initialValue: job)
    }

    private var editableLines: Bool { job.status == "intake" || job.status == "quoted" }
    private var cancellable: Bool {
        ["intake", "quoted", "approved", "in_progress", "ready"].contains(job.status)
    }
    private var partProducts: [ProductRead] { products }
    private var selectedPart: ProductRead? {
        partProductId.flatMap { id in products.first { $0.id == id } }
    }
    private var needsSerial: Bool { kind == "part" && selectedPart?.trackSerials == true }
    private var labourProducts: [ProductRead] { products.filter { !$0.trackInventory && !$0.trackSerials } }
    private var quoteLabel: String {
        job.quoteTotal.map { "Quote \(money(Decimal(string: $0) ?? 0, code: session.currencyCode))" } ?? "Not quoted yet"
    }
    private var awaitingQr: Bool {
        job.status == "ready" && job.shopOwned != true && pendingOrderId != nil
    }

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                ChmabaButton(text: "Close", variant: .ghost, size: .small) { dismiss() }
                Spacer()
                VStack(spacing: 2) {
                    Text("\(job.jobNumber) · \(job.deviceDescription)")
                        .font(.system(size: 14, weight: .heavy))
                        .foregroundStyle(ChmabaColor.textPrimary)
                    Text(job.customerName ?? "Walk-in customer")
                        .font(.system(size: 11))
                        .foregroundStyle(ChmabaColor.muted)
                }
                Spacer()
                ChmabaIconView(icon: .receipt, size: 16, color: ChmabaColor.purple)
                    .frame(width: 44, alignment: .trailing)
            }
            .padding(.horizontal, 16)
            .padding(.vertical, 12)

            ScrollView {
                VStack(alignment: .leading, spacing: 10) {
                    HStack(spacing: 8) {
                        ChmabaBadge(text: repairStatusLabel(job.status), tone: repairStatusTone(job.status))
                        Text(quoteLabel)
                            .font(.system(size: 12, weight: .bold))
                            .foregroundStyle(ChmabaColor.textSecondary)
                    }
                    if let error {
                        Text(error)
                            .font(.system(size: 11))
                            .foregroundStyle(BadgeTone.red.foreground)
                    }
                    sectionLabel("Issue")
                    Text(job.issue)
                        .font(.system(size: 12))
                        .foregroundStyle(ChmabaColor.textPrimary)
                    if let diagnosis = job.diagnosis, !diagnosis.isEmpty {
                        sectionLabel("Diagnosis")
                        Text(diagnosis)
                            .font(.system(size: 12))
                            .foregroundStyle(ChmabaColor.textPrimary)
                    }

                    sectionLabel("Quote lines")
                    if job.lines.isEmpty {
                        Text("No lines yet.")
                            .font(.system(size: 11))
                            .foregroundStyle(ChmabaColor.muted)
                    }
                    ForEach(job.lines) { line in
                        lineRow(line)
                    }
                    if editableLines {
                        lineEditor
                    }

                    actionButtons
                    if job.status == "ready" {
                        if job.shopOwned == true {
                            returnToStockSection
                        } else if awaitingQr {
                            awaitingQrSection
                        } else {
                            collectSection
                        }
                    }
                    if !job.events.isEmpty {
                        sectionLabel("History")
                        ForEach(job.events) { event in
                            Text(eventText(event))
                                .font(.system(size: 10.5))
                                .foregroundStyle(ChmabaColor.muted)
                        }
                    }
                }
                .padding(16)
            }
        }
        .background(ChmabaColor.background)
        .task {
            await loadProducts()
            configurePending(job)
        }
        .task(id: pendingOrderId) {
            guard let orderId = pendingOrderId, !orderId.isEmpty else { return }
            await pollPendingInvoice(orderId: orderId)
        }
    }

    private func sectionLabel(_ text: String) -> some View {
        Text(text)
            .font(.system(size: 10, weight: .bold))
            .foregroundStyle(ChmabaColor.muted)
            .textCase(.uppercase)
    }

    private func eventText(_ event: RepairOrderEvent) -> String {
        let prefix = event.fromStatus.map { "\($0) → " } ?? ""
        let note = event.note.map { " · \($0)" } ?? ""
        return prefix + event.toStatus + note
    }

    private func lineRow(_ line: RepairOrderLine) -> some View {
        HStack {
            VStack(alignment: .leading, spacing: 2) {
                Text("\(line.kind.capitalized) · \(line.description)" + (line.serialNumber.map { " · #\($0)" } ?? ""))
                    .font(.system(size: 11.5, weight: .semibold))
                    .foregroundStyle(ChmabaColor.textPrimary)
                Text("× \(line.quantity) · \(money(Decimal(string: line.unitPrice) ?? 0, code: session.currencyCode))")
                    .font(.system(size: 10.5))
                    .foregroundStyle(ChmabaColor.muted)
            }
            Spacer()
            Text(money(Decimal(string: line.lineTotal) ?? 0, code: session.currencyCode))
                .font(.system(size: 11.5, weight: .heavy))
                .foregroundStyle(ChmabaColor.textPrimary)
            if editableLines {
                ChmabaButton(text: "Remove", variant: .outline, size: .small, enabled: !busy) {
                    removeLine(line.id)
                }
            }
        }
        .padding(8)
        .background(ChmabaColor.backgroundAlt, in: RoundedRectangle(cornerRadius: 10))
    }

    private var lineEditor: some View {
        VStack(alignment: .leading, spacing: 8) {
            ChipRow(items: ["labour", "part", "fee"], title: { $0.capitalized }, selection: $kind)
            if kind == "part" {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 6) {
                        ForEach(partProducts) { product in
                            ChmabaButton(
                                text: product.name,
                                variant: partProductId == product.id ? .primary : .outline,
                                size: .small
                            ) {
                                partProductId = product.id
                                serialNumber = ""
                                if product.trackSerials { quantity = "1" }
                                if descriptionText.isEmpty { descriptionText = product.name }
                            }
                        }
                    }
                }
            }
            if needsSerial {
                ChmabaField(label: "Part serial number") {
                    TextField("Serial on the unit", text: $serialNumber)
                }
            }
            ChmabaField(label: "Description") {
                TextField("Description", text: $descriptionText)
            }
            VStack(spacing: 8) {
                ChmabaField(label: "Qty") {
                    TextField("1", text: $quantity).keyboardType(.decimalPad).disabled(needsSerial)
                }
                ChmabaField(label: "Price") {
                    TextField("0.00", text: $unitPrice).keyboardType(.decimalPad)
                }
            }
            ChmabaButton(
                text: "Add line",
                variant: .outline,
                size: .small,
                enabled: !busy && !descriptionText.isEmpty && !unitPrice.isEmpty
            ) {
                addLine()
            }
        }
    }

    @ViewBuilder
    private var actionButtons: some View {
        VStack(alignment: .leading, spacing: 8) {
            switch job.status {
            case "intake":
                ChmabaButton(text: "Submit quote", variant: .primary, size: .small, enabled: !busy && !job.lines.isEmpty) {
                    act("quote")
                }
            case "quoted":
                ChmabaButton(text: "Customer approved", variant: .primary, size: .small, enabled: !busy) {
                    act("approve")
                }
                ChmabaButton(text: "Decline", variant: .outline, size: .small, enabled: !busy) {
                    act("decline")
                }
            case "approved":
                ChmabaButton(text: "Start repair", variant: .primary, size: .small, enabled: !busy) {
                    act("start")
                }
            case "in_progress":
                ChmabaButton(text: "Mark ready", variant: .primary, size: .small, enabled: !busy) {
                    act("ready")
                }
            default:
                EmptyView()
            }
            if cancellable {
                ChmabaButton(text: "Cancel job", variant: .outline, size: .small, enabled: !busy) {
                    act("cancel")
                }
            }
        }
    }

    private var returnToStockSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            sectionLabel("Shop-owned unit")
            Text("Return it to stock to consume the parts and capitalise their cost into the unit's refurb cost. No customer invoice is created.")
                .font(.system(size: 11))
                .foregroundStyle(ChmabaColor.muted)
            ChmabaButton(
                text: "Return to stock",
                variant: .primary,
                size: .small,
                enabled: !busy,
                fullWidth: true
            ) {
                act("return-to-stock")
            }
        }
    }

    private var awaitingQrSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            sectionLabel("Awaiting KHQR payment")
            if let invoice = pendingInvoice {
                Text("Invoice \(invoice.orderNumber) · \(money(invoice.total.value, code: session.currencyCode))")
                    .font(.system(size: 12, weight: .bold))
                    .foregroundStyle(ChmabaColor.textPrimary)
                if let qr = invoice.pendingQrString {
                    HStack {
                        Spacer()
                        QrCodeView(value: qr)
                            .frame(width: 200, height: 200)
                        Spacer()
                    }
                    Text("Scan to pay. This repair is collected automatically once the payment settles.")
                        .font(.system(size: 10.5))
                        .foregroundStyle(ChmabaColor.muted)
                        .frame(maxWidth: .infinity, alignment: .center)
                } else {
                    Text("Preparing the payment QR...")
                        .font(.system(size: 11))
                        .foregroundStyle(ChmabaColor.muted)
                }
                Text("To take payment another way, cancel invoice \(invoice.orderNumber) in Orders first.")
                    .font(.system(size: 10.5))
                    .foregroundStyle(ChmabaColor.muted)
            } else {
                Text("Preparing the payment QR...")
                    .font(.system(size: 11))
                    .foregroundStyle(ChmabaColor.muted)
            }
        }
    }

    private var collectSection: some View {
        VStack(alignment: .leading, spacing: 8) {
            sectionLabel("Collect payment")
            if !labourProducts.isEmpty {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 6) {
                        ForEach(labourProducts) { product in
                            ChmabaButton(
                                text: product.name,
                                variant: labourProductId == product.id ? .primary : .outline,
                                size: .small
                            ) {
                                labourProductId = product.id
                            }
                        }
                    }
                }
            }
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 6) {
                    ForEach(["cash", "card", "bank", "khqr"], id: \.self) { method in
                        ChmabaButton(
                            text: method == "khqr" ? "KHQR" : method.capitalized,
                            variant: paymentMethod == method ? .primary : .outline,
                            size: .small
                        ) {
                            paymentMethod = method
                        }
                    }
                }
            }
            if paymentMethod == "khqr" {
                Text("Creates a KHQR payment request. The job is collected when the QR is paid.")
                    .font(.system(size: 10.5))
                    .foregroundStyle(ChmabaColor.muted)
            }
            ChmabaButton(
                text: "Collect payment",
                variant: .primary,
                size: .small,
                enabled: !busy && !labourProducts.isEmpty,
                fullWidth: true
            ) {
                collect()
            }
        }
    }

    private func loadProducts() async {
        products = (try? await APIClient.shared.get("products", as: [ProductRead].self)) ?? []
    }

    private func configurePending(_ current: RepairOrder) {
        if current.status == "ready", current.shopOwned != true, let orderId = current.orderId, !orderId.isEmpty {
            if pendingOrderId != orderId {
                pendingInvoice = nil
            }
            pendingOrderId = orderId
        } else {
            pendingOrderId = nil
            pendingInvoice = nil
        }
    }

    private func pollPendingInvoice(orderId: String) async {
        while !Task.isCancelled {
            do {
                let invoice: Order = try await APIClient.shared.get("orders/\(orderId)", as: Order.self)
                if invoice.status == "paid" {
                    let fresh: RepairOrder = try await APIClient.shared.get("repair-orders/\(job.id)", as: RepairOrder.self)
                    job = fresh
                    pendingOrderId = nil
                    pendingInvoice = nil
                    onChanged(fresh)
                    return
                }
                if invoice.status != "payment_pending" {
                    pendingOrderId = nil
                    pendingInvoice = nil
                    return
                }
                pendingInvoice = invoice
            } catch {
                // A transient read failure keeps the panel on its last known QR.
            }
            try? await Task.sleep(nanoseconds: 4_000_000_000)
        }
    }

    private func accept(_ next: RepairOrder) {
        job = next
        configurePending(next)
        onChanged(next)
    }

    private func fail(_ problem: Error, fallback: String) {
        if let apiError = problem as? APIError {
            error = apiError.errorDescription ?? fallback
        } else {
            error = fallback
        }
    }

    private func act(_ name: String) {
        Task {
            busy = true
            error = nil
            do {
                switch try await RepairsAPI.action(job.id, name) {
                case .job(let next):
                    accept(next)
                case .pendingApproval:
                    error = "Sent for manager approval."
                }
            } catch {
                fail(error, fallback: "Could not update the repair order.")
            }
            busy = false
        }
    }

    private func addLine() {
        Task {
            busy = true
            error = nil
            do {
                accept(try await RepairsAPI.addLine(
                    job.id,
                    kind: kind,
                    description: descriptionText.trimmingCharacters(in: .whitespaces),
                    quantity: needsSerial ? "1" : (quantity.isEmpty ? "1" : quantity),
                    unitPrice: unitPrice,
                    productId: kind == "part" ? partProductId?.uuidString : nil,
                    serialNumber: needsSerial ? serialNumber.trimmingCharacters(in: .whitespaces) : nil
                ))
                descriptionText = ""
                quantity = "1"
                unitPrice = ""
                partProductId = nil
                serialNumber = ""
            } catch {
                fail(error, fallback: "Could not add the line.")
            }
            busy = false
        }
    }

    private func removeLine(_ lineId: String) {
        Task {
            busy = true
            error = nil
            do {
                accept(try await RepairsAPI.removeLine(job.id, lineId: lineId))
            } catch {
                fail(error, fallback: "Could not remove the line.")
            }
            busy = false
        }
    }

    private func collect() {
        Task {
            busy = true
            error = nil
            do {
                accept(try await RepairsAPI.collect(
                    job.id,
                    labourProductId: labourProductId?.uuidString,
                    paymentMethod: paymentMethod
                ))
            } catch {
                fail(error, fallback: "Could not collect the repair.")
            }
            busy = false
        }
    }
}

/// Draws the payment QR payload with CoreImage for the repair collection panel.
private struct QrCodeView: View {
    let value: String

    var body: some View {
        Group {
            if let image = Self.makeImage(value) {
                Image(uiImage: image)
                    .interpolation(.none)
                    .resizable()
                    .scaledToFit()
            } else {
                Text("Could not draw the payment QR")
                    .font(.system(size: 10.5))
                    .foregroundStyle(ChmabaColor.muted)
            }
        }
    }

    private static func makeImage(_ value: String) -> UIImage? {
        guard let filter = CIFilter(name: "CIQRCodeGenerator") else { return nil }
        filter.setValue(Data(value.utf8), forKey: "inputMessage")
        filter.setValue("M", forKey: "inputCorrectionLevel")
        guard let output = filter.outputImage else { return nil }
        let transformed = output.transformed(by: CGAffineTransform(scaleX: 10, y: 10))
        let context = CIContext()
        guard let cgImage = context.createCGImage(transformed, from: transformed.extent) else { return nil }
        return UIImage(cgImage: cgImage)
    }
}
