"""Refund split logic for mixed tenders."""
from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

from app.api.v1 import refund_breakdown_from_payments, refund_cash_amount


def test_mixed_payment_refund_is_split_by_tender() -> None:
    payment = SimpleNamespace(
        status="paid",
        provider="mixed",
        amount=Decimal("330.00"),
        provider_metadata={"tenders": [
            {"method": "trade_in", "base_amount": "100.00"},
            {"method": "cash", "base_amount": "230.00"},
        ]},
    )
    rows, method = refund_breakdown_from_payments([payment], Decimal("330.00"))
    assert method == "mixed"
    assert {row["method"]: row["amount"] for row in rows} == {"trade_in": "100.00", "cash": "230.00"}


def test_single_payment_keeps_one_method() -> None:
    payment = SimpleNamespace(status="paid", provider="cash", amount=Decimal("11.00"), provider_metadata=None)
    assert refund_breakdown_from_payments([payment], Decimal("11.00")) == (None, None)


def test_cash_part_of_a_split_refund() -> None:
    refund = SimpleNamespace(method="mixed", total=Decimal("330.00"), breakdown=[{"method": "trade_in", "amount": "100.00"}, {"method": "cash", "amount": "230.00"}])
    assert refund_cash_amount(refund) == Decimal("230.00")
    cash = SimpleNamespace(method="cash", total=Decimal("11.00"), breakdown=None)
    assert refund_cash_amount(cash) == Decimal("11.00")
