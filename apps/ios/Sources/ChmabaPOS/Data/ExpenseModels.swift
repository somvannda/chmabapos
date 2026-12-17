import Foundation

// Expense ledger and profit-and-loss DTOs, mirroring `ExpenseRead`,
// `ExpenseListRead` and `ProfitLossReport` in chmabapos_api/app/schemas.py.
//
// `APIClient` decodes with `.convertFromSnakeCase`, so `spent_on` arrives as
// `spentOn` here. Money stays a String: the API serialises Decimal as a string,
// and parsing it into Double would drift on riel-sized figures.

struct ExpenseCategory: Codable, Sendable, Identifiable {
    let id: String
    let name: String
    let isActive: Bool
    let expenseCount: Int
}

/// Mirrors `ExpenseRead`. A null `storeId` is a company-wide cost.
struct Expense: Codable, Sendable, Identifiable {
    let id: String
    let storeId: String?
    let storeName: String?
    let categoryId: String
    let categoryName: String
    let spentOn: String
    let amount: String
    let taxAmount: String
    let currencyCode: String
    let payee: String?
    let paymentMethod: String
    let reference: String?
    let note: String?
    let receiptUrl: String?
    let status: String
    let recurrence: String
    let nextDueOn: String?
    let recurrenceEndOn: String?
    let createdAt: String?

    var statusLabel: String {
        switch status.lowercased() {
        case "posted": return "Posted"
        case "pending": return "Waiting"
        case "draft": return "Draft"
        case "rejected": return "Rejected"
        case "void": return "Void"
        default: return status.capitalized
        }
    }

    var statusTone: BadgeTone {
        switch status.lowercased() {
        case "posted": return .green
        case "pending": return .yellow
        case "rejected": return .red
        default: return .neutral
        }
    }

    var amountValue: Decimal { Decimal(string: amount) ?? 0 }

    var methodLabel: String {
        switch paymentMethod.lowercased() {
        case "cash": return "Cash"
        case "khqr": return "KHQR"
        case "bank": return "Bank"
        case "card": return "Card"
        case "other": return "Other"
        default: return paymentMethod.capitalized
        }
    }

    /// "15 Dec 2026" from the bare calendar day the API stores.
    var dateLabel: String {
        let parser = DateFormatter()
        parser.dateFormat = "yyyy-MM-dd"
        parser.locale = Locale(identifier: "en_US_POSIX")
        guard let date = parser.date(from: spentOn) else { return spentOn }
        let out = DateFormatter()
        out.dateFormat = "d MMM yyyy"
        out.locale = Locale(identifier: "en_US_POSIX")
        return out.string(from: date)
    }

    var canEdit: Bool { ["draft", "rejected", "pending"].contains(status.lowercased()) }
    var canPost: Bool { ["draft", "rejected"].contains(status.lowercased()) }
    var canVoid: Bool { status.lowercased() == "posted" }
    var canDelete: Bool { ["draft", "rejected"].contains(status.lowercased()) }
}

struct ExpenseSummary: Codable, Sendable {
    let postedTotal: String
    let pendingTotal: String
    let draftTotal: String
    let postedCount: Int
    let pendingCount: Int
    let draftCount: Int
    let count: Int
}

struct ExpenseList: Codable, Sendable {
    let items: [Expense]
    let summary: ExpenseSummary
    let hasMore: Bool
}

/// Mirrors `MediaAssetRead`; only the stored URL is needed when a receipt is attached.
struct MediaAsset: Codable, Sendable {
    let id: String
    let url: String
}

/// The create and update body. Empty strings clear optional text fields on PATCH
/// (the route stores `value.strip() or None` when a key is present) and are
/// normalised to null on POST, so one struct serves both.
struct ExpenseRequest: Encodable, Sendable {
    let spentOn: String
    let amount: String
    let categoryId: String
    let taxAmount: String
    let payee: String
    let paymentMethod: String
    let reference: String
    let note: String
    let receiptUrl: String?
    let recurrence: String
    let recurrenceEndOn: String?
    let submit: Bool
}

// MARK: - Budgets

struct ExpenseBudgetRow: Codable, Sendable, Identifiable {
    let categoryId: String
    let categoryName: String
    let amount: String
    let actual: String
    let variance: String
    let variancePercent: Double
    let overBudget: Bool
    let isActive: Bool

    var id: String { categoryId }
    var amountValue: Decimal { Decimal(string: amount) ?? 0 }
    var actualValue: Decimal { Decimal(string: actual) ?? 0 }
}

struct ExpenseBudgetReport: Codable, Sendable {
    let month: String
    let fromDate: String
    let toDate: String
    let currencyCode: String
    let totalBudget: String
    let totalActual: String
    let unallocatedActual: String
    let overBudget: Bool
    let rows: [ExpenseBudgetRow]

    var totalBudgetValue: Decimal { Decimal(string: totalBudget) ?? 0 }
    var totalActualValue: Decimal { Decimal(string: totalActual) ?? 0 }
}

struct ExpenseBudgetItem: Encodable, Sendable {
    let categoryId: String
    let amount: String
}

struct ExpenseBudgetSetRequest: Encodable, Sendable {
    let month: String
    let items: [ExpenseBudgetItem]
}

// MARK: - Cash flow

struct CashFlowPoint: Codable, Sendable, Identifiable {
    let date: String
    let cashIn: String
    let cashOut: String
    let netCash: String

    var id: String { date }
}

struct CashFlowComparison: Codable, Sendable {
    let fromDate: String
    let toDate: String
    let cashSales: String
    let cashRefunds: String
    let cashExpenses: String
    let cashBuybacks: String
    let cashIn: String
    let cashOut: String
    let netCash: String
}

struct CashFlowReport: Codable, Sendable {
    let fromDate: String
    let toDate: String
    let currencyCode: String
    let cashSales: String
    let cashRefunds: String
    let cashExpenses: String
    let cashBuybacks: String
    let cashIn: String
    let cashOut: String
    let netCash: String
    let series: [CashFlowPoint]
    let previous: CashFlowComparison?

    var netCashValue: Decimal { Decimal(string: netCash) ?? 0 }
}

// MARK: - Profit and loss

struct ProfitLossCategory: Codable, Sendable, Identifiable {
    let categoryId: String?
    let categoryName: String
    let amount: String
    let count: Int
    let sharePercent: Double

    var id: String { categoryId ?? categoryName }
}

struct ProfitLossVendor: Codable, Sendable, Identifiable {
    let payee: String
    let amount: String
    let count: Int

    var id: String { payee }
}

struct ProfitLossMethod: Codable, Sendable, Identifiable {
    let method: String
    let amount: String
    let count: Int

    var id: String { method }
}

struct ProfitLossPoint: Codable, Sendable, Identifiable {
    let period: String
    let label: String
    let revenue: String
    let costOfGoods: String
    let warrantyClaims: String
    let warrantySupplierCredits: String
    let writeOffs: String
    let expenses: String
    let accruedBills: String
    let netProfit: String

    var id: String { period }
}

struct ProfitLossComparison: Codable, Sendable {
    let fromDate: String
    let toDate: String
    let revenue: String
    let costOfGoods: String
    let grossProfit: String
    let warrantyClaims: String
    let warrantySupplierCredits: String
    let writeOffs: String
    let contributionProfit: String
    let expenses: String
    let accruedBills: String
    let netProfit: String
}

struct ProfitLossReport: Codable, Sendable {
    let fromDate: String
    let toDate: String
    let currencyCode: String
    let grossSales: String
    let refunds: String
    let netRevenue: String
    let costOfGoods: String
    let grossProfit: String
    let grossMarginPercent: Double
    let warrantyClaims: String
    let warrantySupplierCredits: String
    let writeOffs: String
    let contributionProfit: String
    let contributionMarginPercent: Double
    let expensesTotal: String
    let accruedBills: String
    let accruedBillCount: Int
    let netProfit: String
    let netMarginPercent: Double
    let expenseCount: Int
    let byCategory: [ProfitLossCategory]
    let byVendor: [ProfitLossVendor]
    let byPaymentMethod: [ProfitLossMethod]
    let series: [ProfitLossPoint]
    let seriesGranularity: String
    let previous: ProfitLossComparison?

    var netProfitValue: Decimal { Decimal(string: netProfit) ?? 0 }
}

// MARK: - Consolidated (all stores)

/// Mirrors `ConsolidatedStoreProfitLoss`, already translated into the company base
/// currency. `currencyCode` is the store's own currency, shown beside its name.
struct ConsolidatedStoreProfitLoss: Codable, Sendable, Identifiable {
    let storeId: String
    let storeName: String
    let currencyCode: String
    let revenue: String
    let costOfGoods: String
    let grossProfit: String
    let warrantyClaims: String
    let warrantySupplierCredits: String
    let writeOffs: String
    let contributionProfit: String
    let expenses: String
    let accruedBills: String
    let netProfit: String

    var id: String { storeId }
    var netProfitValue: Decimal { Decimal(string: netProfit) ?? 0 }
}

struct ConsolidatedProfitLossReport: Codable, Sendable {
    let fromDate: String
    let toDate: String
    let baseCurrencyCode: String
    let storesCount: Int
    let revenue: String
    let costOfGoods: String
    let grossProfit: String
    let warrantyClaims: String
    let warrantySupplierCredits: String
    let writeOffs: String
    let contributionProfit: String
    let storeExpenses: String
    let companyExpenses: String
    let expensesTotal: String
    let accruedBills: String
    let netProfit: String
    let perStore: [ConsolidatedStoreProfitLoss]

    var netProfitValue: Decimal { Decimal(string: netProfit) ?? 0 }
    var companyExpensesValue: Decimal { Decimal(string: companyExpenses) ?? 0 }
}

struct ConsolidatedStoreCashFlow: Codable, Sendable, Identifiable {
    let storeId: String
    let storeName: String
    let currencyCode: String
    let cashSales: String
    let cashRefunds: String
    let cashExpenses: String
    let cashBuybacks: String
    let cashIn: String
    let cashOut: String
    let netCash: String

    var id: String { storeId }
    var netCashValue: Decimal { Decimal(string: netCash) ?? 0 }
}

struct ConsolidatedCashFlowReport: Codable, Sendable {
    let fromDate: String
    let toDate: String
    let baseCurrencyCode: String
    let storesCount: Int
    let cashSales: String
    let cashRefunds: String
    let cashExpenses: String
    let cashBuybacks: String
    let cashIn: String
    let cashOut: String
    let netCash: String
    let perStore: [ConsolidatedStoreCashFlow]

    var netCashValue: Decimal { Decimal(string: netCash) ?? 0 }
}
