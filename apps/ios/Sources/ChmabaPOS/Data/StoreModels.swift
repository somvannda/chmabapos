import Foundation

// Store DTOs for the customers and inventory screens, mirroring
// chmabapos_api/app/schemas.py.

// MARK: - Inventory

/// Mirrors `InventoryRead` (schemas.py:1405).
struct InventoryItem: Codable, Sendable, Identifiable {
    let storeId: UUID
    let productId: UUID
    let productName: String
    let sku: String
    let price: APIDecimal
    /// Null when the product has no cost recorded. The UI must NOT treat a missing
    /// cost as zero when valuing stock -- the Android client only counts priced rows.
    let costPrice: APIDecimal?
    /// Exact value of the units on hand, valued from received serial/PO/batch costs
    /// with the catalog cost as fallback. Null when a unit has no cost basis.
    let stockCost: APIDecimal?
    let onHand: Double
    let reorderPoint: Int
    let status: Status
    let trackSerials: Bool
    let image: String?
    /// A product sold in variants keeps its stock on these and leaves `onHand` at
    /// zero; empty for a product with a single balance.
    let variants: [InventoryVariant]

    var id: UUID { productId }

    enum Status: String, Codable, Sendable {
        case healthy, low, out
    }

    /// The units this line actually holds.
    var stockUnits: Double {
        variants.isEmpty ? onHand : variants.reduce(0) { $0 + $1.onHand }
    }

    /// Value of this line, or nil when a unit on hand has no cost basis. The API
    /// returns the exact received-cost total in `stockCost` first; older payloads
    /// fall back to `on_hand × cost_price`.
    var stockValue: Decimal? {
        if variants.isEmpty {
            if let total = stockCost { return total.value }
            guard let cost = costPrice else { return onHand > 0 ? nil : Decimal.zero }
            return cost.value * Decimal(onHand)
        }
        var total: Decimal = 0
        for variant in variants where variant.onHand > 0 {
            if let variantTotal = variant.stockCost {
                total += variantTotal.value
                continue
            }
            guard let cost = variant.costPrice ?? costPrice else { return nil }
            total += cost.value * Decimal(variant.onHand)
        }
        return total
    }

    /// Healthy above the reorder point; low at or below it; out at zero. Judged on
    /// the units the variants hold, not on the always-empty product row.
    var stockStatus: Status {
        if stockUnits <= 0 { return .out }
        return stockUnits <= Double(reorderPoint) ? .low : .healthy
    }

    var badgeTone: BadgeTone {
        switch stockStatus {
        case .healthy: return .green
        case .low: return .yellow
        case .out: return .red
        }
    }
}

/// One variant of a stocked product, as `InventoryRead` reports it.
struct InventoryVariant: Codable, Sendable {
    let variantId: UUID?
    let name: String
    let sku: String?
    /// Null falls back to the product's cost.
    let costPrice: APIDecimal?
    /// Exact value of this variant's units on hand, when a cost basis exists.
    let stockCost: APIDecimal?
    let onHand: Double
    let reorderPoint: Int
    let status: InventoryItem.Status?
}

// MARK: - Customers

/// Mirrors `CustomerRead` (schemas.py:1671).
///
/// NOTE this carries no order count or lifetime spend -- those exist only on
/// `CustomerDetailRead`. The prototype's list rows show both; the Android client
/// shows points instead, because points are the only figure the list actually
/// returns. Same choice here.
struct Customer: Codable, Sendable, Identifiable {
    let id: UUID
    let name: String
    let phone: String?
    let email: String?
    let notes: String?
    let points: APIDecimal
    let isActive: Bool
    let createdAt: Date

    /// The prototype shows "phone · N orders"; with no count available this is the
    /// contact line the Android client falls back to.
    var contact: String {
        phone ?? email ?? "No contact details"
    }
}

/// Mirrors `CustomerDetailRead` (schemas.py:1682).
///
/// The embedded orders are the FULL `OrderRead` shape, not a summary -- the API
/// nests `list[OrderRead]`.
struct CustomerDetail: Codable, Sendable {
    let customer: Customer
    let ordersCount: Int
    let totalSpent: APIDecimal
    let orders: [Order]
}

/// One line of an order, from `OrderItemRead`.
///
/// `modifiers` is the API's own free-form list (a name and a price delta per option), so it
/// is held as `JSONValue` and rendered as text rather than mapped onto fields that would be
/// empty for most lines.
struct OrderItem: Codable, Sendable, Identifiable {
    let id: UUID
    let productName: String
    let sku: String
    let quantity: Double
    let unitPrice: APIDecimal
    let lineTotal: APIDecimal
    let variantName: String?
    let modifiers: [JSONValue]?

    /// "Large · Oat milk" where the API sent any, else the bare variant, else nothing.
    var optionSummary: String {
        var parts: [String] = []
        if let variantName, !variantName.isEmpty { parts.append(variantName) }
        for modifier in modifiers ?? [] {
            let text = modifier.displayText
            if !text.isEmpty, text != "—" { parts.append(text) }
        }
        return parts.joined(separator: " · ")
    }
}

/// Mirrors `OrderRead` (schemas.py:1889) for the orders list and detail.
///
/// Only the fields the screens use are declared; Codable ignores the rest, so this
/// does not have to track the 30-odd keys OrderRead carries (delivery, reservation,
/// deposit and pickup state included).
struct Order: Codable, Sendable, Identifiable {
    let id: UUID
    let orderNumber: String
    let status: String
    let customerName: String?
    let currencyCode: String
    let subtotal: APIDecimal
    let discount: APIDecimal
    let tax: APIDecimal
    let total: APIDecimal
    let amountPaid: APIDecimal
    let changeAmount: APIDecimal
    let changeCurrencyCode: String?
    let createdAt: Date
    let paidAt: Date?
    let tenders: [OrderTender]
    /// The order's lines. `OrderRead` always carries them, but the orders LIST endpoint is a
    /// different weight, so this defaults rather than making the whole payload undecodable if
    /// a payload ever omits it.
    var items: [OrderItem] = []
    /// Payment records (providers, statuses and the pending KHQR payload).
    var payments: [OrderPayment]? = nil

    /// The pending KHQR string, when a provider payment is waiting to be scanned.
    var pendingQrString: String? {
        (payments ?? []).compactMap { $0.qrString }.first { !$0.isEmpty }
    }

    /// The Android client reads the tender whose `kind == "payment"` -- a change
    /// tender is also in the list and would otherwise be mistaken for the method.
    var paymentMethod: String? {
        tenders.first { $0.kind == "payment" }?.method
    }

    var methodLabel: String { paymentMethod?.uppercased() ?? "—" }

    var tenderTone: BadgeTone {
        switch paymentMethod?.lowercased() {
        case "khqr": return .violet
        case "cash": return .green
        default: return .neutral
        }
    }

    /// Order status, mapped to the prototype's six tones. The API's status strings
    /// include a family of failure states, which the Android client collapses to
    /// "failed".
    var displayStatus: String {
        switch status.lowercased() {
        case "paid", "completed": return "Paid"
        case "pending", "payment_pending": return "Pending"
        case "pickup", "ready_for_pickup": return "Pickup"
        case "cancelled", "canceled": return "Cancelled"
        case "refunded", "partially_refunded": return "Refunded"
        case "failed", "payment_failed", "expired": return "Failed"
        default: return status.capitalized
        }
    }

    var badgeTone: BadgeTone {
        switch status.lowercased() {
        case "paid", "completed": return .green
        case "pending", "payment_pending": return .yellow
        case "pickup", "ready_for_pickup": return .violet
        case "cancelled", "canceled": return .neutral
        case "refunded", "partially_refunded": return .violet
        default: return .neutral
        }
    }

    var timeLabel: String {
        let out = DateFormatter()
        out.dateFormat = "h:mm a"
        out.locale = Locale(identifier: "en_US_POSIX")
        return out.string(from: createdAt)
    }
}

/// Mirrors `OrderTenderRead` (schemas.py:1931).
struct OrderTender: Codable, Sendable {
    let kind: String
    let method: String
    let amount: APIDecimal
    let currencyCode: String
}

/// Mirrors `PaymentRead`, trimmed to what a pending KHQR panel needs.
struct OrderPayment: Codable, Sendable {
    let provider: String?
    let status: String?
    let amount: APIDecimal?
    let currencyCode: String?
    let externalId: String?
    let qrString: String?
    let checkoutUrl: String?
}

// MARK: - Suppliers and purchasing
//
// Both endpoints return PLAIN DICTS, not pydantic models (v1.py:9036 and :9144), so
// there is no schema to read. The key names below come from the route bodies that
// build them. `id` is serialised with str(), so these are Strings, not UUIDs.

/// Mirrors the dict built by `list_suppliers` (v1.py:9039).
///
/// Note what is absent: no payment terms, no balance, no product count. The prototype
/// shows none of those either, which is why its rows are just name + contact.
struct Supplier: Codable, Sendable, Identifiable {
    let id: String
    let name: String
    let contactName: String?
    let phone: String?
    let email: String?
    let isActive: Bool

    var contact: String {
        contactName ?? phone ?? email ?? "No contact details"
    }
}

/// One line of a purchase order's snapshot (v1.py:9186).
struct PurchaseLine: Codable, Sendable {
    let productId: String?
    let productName: String?
    let sku: String?
    let variantId: String?
    let variantName: String?
    let quantity: Int
    let unitCost: String?
    /// Optional selling-price override frozen onto the stock this line receives.
    let sellingPrice: String?
    /// What actually arrived on the line. Absent until the order is received or partly
    /// received, and the signal that the line carries a cost which can be corrected.
    let receivedQuantity: Double?

    var displayName: String { productName ?? sku ?? "Item" }

    /// Units received from this line; zero while the order is still only ordered.
    var receivedUnits: Double { receivedQuantity ?? 0 }

    /// Whether the sheet should offer a cost correction for this line. Only a received
    /// line carries a cost to restate, and the API needs the product id to find it.
    var canCorrectCost: Bool {
        guard receivedUnits > 0, let productId else { return false }
        return !productId.isEmpty
    }
}

/// Body for `PATCH /purchases/{id}/lines/cost`. `APIClient` encodes keys snake_case,
/// and a nil `variantId` is omitted, which the schema reads as the product-level line.
struct PurchaseLineCostRequest: Encodable, Sendable {
    let productId: String
    let variantId: String?
    let unitCost: String
}

/// The correction endpoint's answer: the restated line snapshots and how many units the
/// write touched, plus how many already-sold units kept their posted cost.
struct PurchaseLineCostResult: Decodable, Sendable {
    let items: [PurchaseLine]
    let unitsSold: Int
}

/// Body for `PATCH /purchases/{id}` line replacement. The API keeps any received quantity on a
/// line that already arrived and refuses changing that line's cost here.
struct PurchaseOrderUpdateItemRequest: Encodable, Sendable {
    let productId: String
    let variantId: String?
    let quantity: Int
    let unitCost: String?
    let sellingPrice: String?
}

/// Body for `PATCH /purchases/{id}`: replaces supplier, note and lines on an open order.
struct PurchaseOrderUpdateRequest: Encodable, Sendable {
    let supplierId: String?
    let note: String?
    let items: [PurchaseOrderUpdateItemRequest]
}

/// Mirrors the dict built by `list_purchases` (v1.py:9149).
struct PurchaseOrder: Codable, Sendable, Identifiable {
    let id: String
    let poNumber: String
    let status: String
    let supplier: String?
    let supplierId: String?
    let note: String?
    let items: [PurchaseLine]
    let createdAt: String?
    let orderedAt: String?
    let receivedAt: String?

    /// The payload carries no total, but each line DOES carry a unit cost, so the
    /// total is derivable. Returns nil when no line has a cost rather than showing a
    /// misleading zero -- the Android client shows "—" here because it never
    /// multiplies the lines out.
    var computedTotal: Decimal? {
        var total = Decimal.zero
        var priced = false
        for line in items {
            guard let raw = line.unitCost, let cost = Decimal(string: raw) else { continue }
            total += cost * Decimal(line.quantity)
            priced = true
        }
        return priced ? total : nil
    }

    var lineCount: Int { items.count }

    var badgeTone: BadgeTone {
        switch status.lowercased() {
        case "received": return .green
        // The API writes "partially_received" (v1.py receive_purchase), not "partial".
        case "partial", "partially_received": return .yellow
        case "draft": return .neutral
        default: return .blue
        }
    }

    var displayStatus: String {
        switch status.lowercased() {
        case "partial", "partially_received": return "Partial"
        default: return status.capitalized
        }
    }

    /// "4 Oct" from the ISO date. Same prefix-parsing approach the reports rows use.
    var dateLabel: String {
        let raw = orderedAt ?? createdAt ?? ""
        guard raw.count >= 10 else { return "—" }
        let parser = DateFormatter()
        parser.dateFormat = "yyyy-MM-dd"
        parser.locale = Locale(identifier: "en_US_POSIX")
        guard let date = parser.date(from: String(raw.prefix(10))) else { return "—" }
        let out = DateFormatter()
        out.dateFormat = "d MMM"
        out.locale = Locale(identifier: "en_US_POSIX")
        return out.string(from: date)
    }
}
