"""The audited guide copy no longer points at controls that do not exist."""
from __future__ import annotations

from app import guide_content

BAD = [
    "Tables and Delivery appear",
    "Dine-in or Delivery",
    "Tap Iced Latte - 16 oz",
    "minus quantity",
    "approval requirement for larger discounts",
    "Open the ticket and choose Charge",
    "Choose Fire for the course",
    "Add batch and expiry on receipt",
    "Set unit cost and supplier warranty",
    "per-course firing is not available",
    "choose whether to replace or merge",
    "Use Restock",
    "Open the Margin report",
    "Open the table row and print its QR code",
    "choose Invite.",
    "Choose Refund.",
]


def test_seeded_guide_copy_matches_the_shipped_ui() -> None:
    text = "\n".join(
        step
        for guide in guide_content.GUIDES
        for section in guide["sections"]
        for step in section.get("steps", [])
    )
    for phrase in BAD:
        assert phrase not in text, f"stale guide instruction: {phrase}"
