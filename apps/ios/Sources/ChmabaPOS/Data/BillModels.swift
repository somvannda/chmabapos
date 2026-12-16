import Foundation

// Vendor bill DTOs, mirroring `SupplierBillRead` and `BillsDueReport` in
// chmabapos_api/app/schemas.py. `APIClient` decodes with `.convertFromSnakeCase`,
// so `vendor_name` arrives as `vendorName`.

enum BillStatus: String, Sendable {
    case open, overdue, paid, void

    var label: String {
        switch self {
        case .open: return "Open"
        case .overdue: return "Overdue"
        case .paid: return "Paid"
        case .void: return "Void"
        }
    }

    var tone: BadgeTone {
        switch self {
        case .open: return .blue
        case .overdue: return .red
        case .paid: return .green
        case .void: return .neutral
        }
    }
}

struct SupplierBill: Codable, Sendable, Identifiable {
    let id: String
    let storeId: String
    let storeName: String?
    let supplierId: String?
    let vendorName: String
    let categoryId: String
    let categoryName: String
    let invoiceNumber: String
    let issuedOn: String
    let dueOn: String
    let amount: String
    let taxAmount: String
    let currencyCode: String
    let status: String
    let paidOn: String?
    let paymentMethod: String?
    let expenseId: String?
    let notes: String?
    let daysOverdue: Int
    let isOverdue: Bool
    let createdAt: String?

    var amountValue: Decimal { Decimal(string: amount) ?? 0 }

    var billStatus: BillStatus {
        switch status.lowercased() {
        case "paid": return .paid
        case "void": return .void
        default: return isOverdue ? .overdue : .open
        }
    }

    var statusLabel: String {
        billStatus == .overdue ? "Overdue \(daysOverdue)d" : billStatus.label
    }

    var isOpen: Bool {
        ["open", "overdue"].contains(billStatus)
    }

    var summaryLine: String {
        "\(invoiceNumber) · \(categoryName)"
    }
}

struct BillAgingBucket: Codable, Sendable, Identifiable {
    let label: String
    let amount: String
    let count: Int

    var id: String { label }
    var amountValue: Decimal { Decimal(string: amount) ?? 0 }
}

struct BillVendor: Codable, Sendable, Identifiable {
    let vendorName: String
    let openTotal: String
    let overdueTotal: String
    let count: Int

    var id: String { vendorName }
}

struct BillsDueReport: Codable, Sendable {
    let asOfDate: String
    let horizonDays: Int
    let currencyCode: String
    let totalOpen: String
    let openCount: Int
    let totalOverdue: String
    let overdueCount: Int
    let totalDueSoon: String
    let dueSoonCount: Int
    let aging: [BillAgingBucket]
    let byVendor: [BillVendor]
    let bills: [SupplierBill]
}

/// Body for both create and edit. Empty notes clears the field on PATCH.
struct SupplierBillRequest: Encodable, Sendable {
    let vendorName: String
    let categoryId: String
    let invoiceNumber: String
    let issuedOn: String
    let dueOn: String
    let amount: String
    let taxAmount: String
    let notes: String
}

struct SupplierBillPayRequest: Encodable, Sendable {
    let paidOn: String
    let paymentMethod: String
    let reference: String?
}
