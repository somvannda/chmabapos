import Foundation

/// Repair orders (docs/repair-order-plan.md), mirroring the API's
/// `/repair-orders` surface. The client drives the job workflow; the invoice
/// is created by `collect` on the server at the approved quote prices.
struct RepairOrderLine: Codable, Hashable, Identifiable {
    let id: String
    let kind: String
    let description: String
    let quantity: String
    let unitPrice: String
    let lineTotal: String
    let productId: String?
    let variantId: String?
    let serialNumber: String?
    let unitCost: String?
    let stockConsumed: Bool?
}

struct RepairOrderEvent: Codable, Hashable, Identifiable {
    let id: String
    let fromStatus: String?
    let toStatus: String
    let note: String?
    let createdAt: String?
}

struct RepairOrder: Codable, Hashable, Identifiable {
    let id: String
    let jobNumber: String
    let customerId: String?
    let customerName: String?
    let serialNumber: String?
    let deviceDescription: String
    let accessories: [String]?
    let issue: String
    let diagnosis: String?
    let status: String
    let shopOwned: Bool?
    let quoteTotal: String?
    let promisedAt: String?
    let orderId: String?
    let receivedAt: String?
    let completedAt: String?
    let collectedAt: String?
    let lines: [RepairOrderLine]
    let events: [RepairOrderEvent]
}

struct RepairOrderCreateBody: Encodable {
    let deviceDescription: String
    let issue: String
    let serialNumber: String?
}

struct RepairOrderLineBody: Encodable {
    let kind: String
    let description: String
    let quantity: String
    let unitPrice: String
    let productId: String?
    let serialNumber: String?
}

struct RepairOrderActionBody: Encodable {
    let note: String?
}

struct RepairOrderCollectBody: Encodable {
    let labourProductId: String?
    let paymentMethod: String
}

/// A transition either returns the updated job or queues a manager approval.
enum RepairActionOutcome {
    case job(RepairOrder)
    case pendingApproval
}

func repairStatusLabel(_ status: String) -> String {
    switch status {
    case "intake": return "Intake"
    case "quoted": return "Quoted"
    case "approved": return "Approved"
    case "in_progress": return "In progress"
    case "ready": return "Ready"
    case "collected": return "Collected"
    case "returned_to_stock": return "Back in stock"
    case "warranty": return "Warranty"
    case "declined": return "Declined"
    case "cancelled": return "Cancelled"
    default: return status.capitalized
    }
}

func repairStatusTone(_ status: String) -> BadgeTone {
    switch status {
    case "intake": return .yellow
    case "quoted", "approved", "in_progress": return .violet
    case "ready": return .green
    case "declined": return .red
    default: return .neutral
    }
}

enum RepairsAPI {
    static func list() async throws -> [RepairOrder] {
        try await APIClient.shared.get("repair-orders?limit=200", as: [RepairOrder].self)
    }

    static func create(device: String, issue: String, serial: String?) async throws -> RepairOrder {
        try await APIClient.shared.post(
            "repair-orders",
            body: RepairOrderCreateBody(deviceDescription: device, issue: issue, serialNumber: serial),
            as: RepairOrder.self
        )
    }

    static func addLine(
        _ id: String,
        kind: String,
        description: String,
        quantity: String,
        unitPrice: String,
        productId: String?,
        serialNumber: String?
    ) async throws -> RepairOrder {
        try await APIClient.shared.post(
            "repair-orders/\(id)/lines",
            body: RepairOrderLineBody(
                kind: kind,
                description: description,
                quantity: quantity,
                unitPrice: unitPrice,
                productId: productId,
                serialNumber: serialNumber
            ),
            as: RepairOrder.self
        )
    }

    static func removeLine(_ id: String, lineId: String) async throws -> RepairOrder {
        try await APIClient.shared.delete("repair-orders/\(id)/lines/\(lineId)", as: RepairOrder.self)
    }

    static func action(_ id: String, _ action: String) async throws -> RepairActionOutcome {
        let data = try await APIClient.shared.post(
            "repair-orders/\(id)/\(action)",
            body: RepairOrderActionBody(note: nil)
        )
        if let object = try? JSONSerialization.jsonObject(with: data),
           let payload = object as? [String: Any],
           payload["status"] as? String == "pending_approval" {
            return .pendingApproval
        }
        return .job(try APIClient.shared.decode(data, as: RepairOrder.self))
    }

    static func collect(_ id: String, labourProductId: String?, paymentMethod: String) async throws -> RepairOrder {
        try await APIClient.shared.post(
            "repair-orders/\(id)/collect",
            body: RepairOrderCollectBody(labourProductId: labourProductId, paymentMethod: paymentMethod),
            as: RepairOrder.self
        )
    }
}
