from __future__ import annotations

from decimal import Decimal

import httpx
import pytest

from app.config import settings
from app.services.payments import chamabapay
from app.services.payments.base import PaymentProviderError, ProviderPayment
from app.services.payments.chamabapay import ChmabaPayClient
from app.services.payments.registry import payment_provider_for

pytestmark = pytest.mark.asyncio


async def test_chamabapay_mock_create_payment_returns_normalized_qr() -> None:
    client = ChmabaPayClient(mode="mock")
    payment = await client.create_payment(Decimal("4.95"), "CHM-000001", metadata={"type": "pos_order"})
    assert isinstance(payment, ProviderPayment)
    assert payment.provider == "chamabapay"
    assert payment.status == "pending"
    assert payment.amount == Decimal("4.95")
    assert payment.reference_id == "CHM-000001"
    assert payment.qr_string and payment.checkout_url
    assert payment.metadata == {"type": "pos_order"}


async def test_chamabapay_mock_ensure_store_activates() -> None:
    client = ChmabaPayClient(mode="mock")
    store = await client.ensure_store("store-abc", "https://link.payway.com.kh/ABAPAYpe518710Y", merchant_name="Main")
    assert store["id"].startswith("st_")
    assert store["status"] == "active"


async def test_chamabapay_mock_list_stores_has_internal() -> None:
    client = ChmabaPayClient(mode="mock")
    stores = await client.list_stores()
    assert any(store.get("is_internal") for store in stores)


async def test_mask_secret() -> None:
    from app.api.admin import _mask_secret

    assert _mask_secret(None) is None
    assert _mask_secret("short") == "*****"
    assert _mask_secret("ck_live_1234567890abcdef") == "ck_live_...cdef"
    assert _mask_secret("whsec_abcdefghijklmnop") == "whsec_...mnop"
    assert _mask_secret("abcdefghijklmnop") == "abcdef...mnop"


async def test_chamabapay_live_requires_api_key() -> None:
    client = ChmabaPayClient(mode="live", api_key=None)
    with pytest.raises(PaymentProviderError):
        await client.create_payment(Decimal("1.00"), "ref", store_ref="st_x")


async def test_chamabapay_live_requires_store_ref() -> None:
    client = ChmabaPayClient(mode="live", api_key="ck_live_test")
    with pytest.raises(PaymentProviderError):
        await client.create_payment(Decimal("1.00"), "ref")


async def test_registry_selects_chamabapay(monkeypatch) -> None:
    async def fake_settings(_db):
        return {"payments_provider": "chamabapay", "chamabapay_mode": "mock"}

    monkeypatch.setattr("app.services.payments.registry.load_payment_settings", fake_settings)
    provider = await payment_provider_for(db=None)  # type: ignore[arg-type]
    assert provider.name == "chamabapay"


async def test_active_payment_provider_selects_chamabapay(monkeypatch) -> None:
    from app.api import v1

    async def fake_settings(_db):
        return {"payments_provider": "chamabapay", "chamabapay_mode": "mock"}

    monkeypatch.setattr(v1, "load_payment_settings", fake_settings)
    provider = await v1.active_payment_provider(db=None)  # type: ignore[arg-type]
    assert provider.name == "chamabapay"


async def test_resolve_platform_store_prefers_db_over_env(monkeypatch) -> None:
    """A stored admin setting wins over the environment default."""
    from app.api import v1

    async def fake_settings(_db):
        return {"chamabapay_platform_store_id": "st_from_db"}

    monkeypatch.setattr(v1, "load_payment_settings", fake_settings)
    monkeypatch.setattr(v1.settings, "chamabapay_platform_store_id", "st_from_env")

    class _Provider:
        async def list_stores(self):
            return [{"id": "st_from_db", "is_internal": True, "status": "active"}]

    assert await v1.resolve_platform_store_id(None, _Provider()) == "st_from_db"  # type: ignore[arg-type]


async def test_resolve_platform_store_keeps_a_configured_store_the_list_omits(monkeypatch) -> None:
    """Absence from ``list_stores`` is not proof the platform store is gone.

    ChmabaPay scopes that list to the API key's account, and the platform's own
    store can live outside it. Dropping a configured id just because it is not
    listed would break every plan checkout.
    """
    from app.api import v1

    async def fake_settings(_db):
        return {"chamabapay_platform_store_id": "st_platform"}

    async def fake_save(_db, updates):  # pragma: no cover - must not be called
        raise AssertionError("a configured store that is merely unlisted must not be replaced")

    monkeypatch.setattr(v1, "load_payment_settings", fake_settings)
    monkeypatch.setattr(v1, "save_payment_settings", fake_save)

    class _Provider:
        async def list_stores(self):
            return [{"id": "st_other", "is_internal": False, "status": "active"}]

    assert await v1.resolve_platform_store_id(None, _Provider()) == "st_platform"  # type: ignore[arg-type]


async def test_resolve_platform_store_replaces_a_disabled_configured_store(monkeypatch) -> None:
    """A store disabled in ChmabaPay must not keep every checkout failing.

    This is the production outage: the cached store was the payment probe's,
    which ChmabaPay disabled, and plan checkouts answered 502 ``store_not_found``
    until someone edited settings by hand.
    """
    from app.api import v1

    async def fake_settings(_db):
        return {"chamabapay_platform_store_id": "st_disabled"}

    saved: dict[str, str] = {}

    async def fake_save(_db, updates):
        saved.update(updates)

    monkeypatch.setattr(v1, "load_payment_settings", fake_settings)
    monkeypatch.setattr(v1, "save_payment_settings", fake_save)

    class _Provider:
        async def list_stores(self):
            return [
                {"id": "st_disabled", "is_internal": True, "status": "disabled", "external_id": "chamabapay-internal-probe"},
                {"id": "st_hq", "is_internal": True, "status": "active", "external_id": "chmaba-hq"},
            ]

    assert await v1.resolve_platform_store_id(None, _Provider()) == "st_hq"  # type: ignore[arg-type]
    assert saved["chamabapay_platform_store_id"] == "st_hq"


async def test_resolve_platform_store_auto_detects_and_caches(monkeypatch) -> None:
    from app.api import v1

    async def fake_settings(_db):
        return {}

    saved: dict[str, str] = {}

    async def fake_save(_db, updates):
        saved.update(updates)

    monkeypatch.setattr(v1, "load_payment_settings", fake_settings)
    monkeypatch.setattr(v1.settings, "chamabapay_platform_store_id", None)
    monkeypatch.setattr(v1, "save_payment_settings", fake_save)

    class _Provider:
        async def list_stores(self):
            return [{"id": "st_internal", "is_internal": True}]

    assert await v1.resolve_platform_store_id(None, _Provider()) == "st_internal"  # type: ignore[arg-type]
    assert saved["chamabapay_platform_store_id"] == "st_internal"


async def test_resolve_platform_store_skips_the_payment_probe_store(monkeypatch) -> None:
    """The smoke's ``Internal Probe`` store is internal but must never be picked.

    Caching it was what pointed plan fees at a store ChmabaPay later disabled.
    """
    from app.api import v1

    async def fake_settings(_db):
        return {}

    saved: dict[str, str] = {}

    async def fake_save(_db, updates):
        saved.update(updates)

    monkeypatch.setattr(v1, "load_payment_settings", fake_settings)
    monkeypatch.setattr(v1.settings, "chamabapay_platform_store_id", None)
    monkeypatch.setattr(v1, "save_payment_settings", fake_save)

    class _Provider:
        async def list_stores(self):
            return [
                {"id": "st_probe", "is_internal": True, "status": "active", "external_id": "chamabapay-internal-probe"},
                {"id": "st_disabled", "is_internal": True, "status": "disabled"},
                {"id": "st_hq", "is_internal": True, "status": "active"},
            ]

    assert await v1.resolve_platform_store_id(None, _Provider()) == "st_hq"  # type: ignore[arg-type]
    assert saved["chamabapay_platform_store_id"] == "st_hq"


async def test_resolve_platform_store_returns_none_when_nothing_is_usable(monkeypatch) -> None:
    from app.api import v1

    async def fake_settings(_db):
        return {"chamabapay_platform_store_id": "st_disabled"}

    async def fake_save(_db, updates):  # pragma: no cover - nothing is saved
        raise AssertionError("there is no usable store to cache")

    monkeypatch.setattr(v1, "load_payment_settings", fake_settings)
    monkeypatch.setattr(v1, "save_payment_settings", fake_save)

    class _Provider:
        async def list_stores(self):
            return [{"id": "st_disabled", "is_internal": True, "status": "disabled"}]

    assert await v1.resolve_platform_store_id(None, _Provider()) is None  # type: ignore[arg-type]


async def test_plan_checkout_failure_detail_names_the_setting_for_unknown_store() -> None:
    from app.api import v1

    detail = v1._plan_checkout_failure_detail(PaymentProviderError("ChmabaPay rejected the request (store_not_found)"))
    assert "ChmabaPay store" in detail
    assert "Settings -> Payments" in detail

    passthrough = v1._plan_checkout_failure_detail(PaymentProviderError("ChmabaPay request failed (502)"))
    assert passthrough == "ChmabaPay request failed (502)"


class _SimpleMerchant:
    def __init__(self) -> None:
        self.aba_payway_link: str | None = None
        self.aba_payway_status = "none"
        self.chamabapay_store_id: str | None = None


class _EnsureStoreProvider:
    name = "chamabapay"

    def __init__(self) -> None:
        self.calls: list[tuple] = []

    async def ensure_store(self, external_id, raw_link, *, merchant_account_id=None, merchant_name=None, store_id=None, currency="USD"):
        self.calls.append((external_id, raw_link, merchant_account_id, merchant_name, store_id))
        return {"id": store_id or "st_test", "status": "active", "external_id": external_id}


async def test_sync_aba_payway_link_activates_via_chamabapay(monkeypatch) -> None:
    from app.api import v1

    fake = _EnsureStoreProvider()

    async def fake_provider(_db):
        return fake

    monkeypatch.setattr(v1, "payment_provider_for", fake_provider)
    merchant = _SimpleMerchant()
    status = await v1.sync_aba_payway_link(
        None,  # type: ignore[arg-type]
        merchant,
        "https://link.payway.com.kh/ABAPAYpe518710Y",
        external_id="store:abc",
        merchant_name="Main",
    )
    assert status == "active"
    assert merchant.aba_payway_status == "active"
    assert merchant.chamabapay_store_id == "st_test"
    assert fake.calls[0][2] == "ABAPAYpe518710Y"


async def test_sync_aba_payway_link_legacy_provider_stays_pending(monkeypatch) -> None:
    from app.api import v1

    class _Legacy:
        name = "cutluy"

    async def fake_provider(_db):
        return _Legacy()

    monkeypatch.setattr(v1, "payment_provider_for", fake_provider)
    merchant = _SimpleMerchant()
    status = await v1.sync_aba_payway_link(
        None,  # type: ignore[arg-type]
        merchant,
        "https://link.payway.com.kh/ABC",
        external_id="store:abc",
        merchant_name="Main",
    )
    assert status == "pending"
    assert merchant.chamabapay_store_id is None


async def test_sync_aba_payway_link_error_on_provider_failure(monkeypatch) -> None:
    from app.api import v1

    class _Failing:
        name = "chamabapay"

        async def ensure_store(self, *args, **kwargs):
            raise PaymentProviderError("bad link")

    async def fake_provider(_db):
        return _Failing()

    monkeypatch.setattr(v1, "payment_provider_for", fake_provider)
    merchant = _SimpleMerchant()
    status = await v1.sync_aba_payway_link(
        None,  # type: ignore[arg-type]
        merchant,
        "https://link.payway.com.kh/BAD",
        external_id="store:abc",
        merchant_name="Main",
    )
    assert status == "error"
    assert merchant.chamabapay_store_id is None


async def test_sync_aba_payway_link_failure_keeps_a_working_link(monkeypatch) -> None:
    """A provider blip must not disconnect a link that already mints KHQR.

    Clearing the store reference on any error left the merchant permanently with
    "KHQR checkout is unavailable until the ... link is active" until someone
    re-saved the link, so a single failed test took the till's KHQR away.
    """
    from app.api import v1

    class _Failing:
        name = "chamabapay"

        async def ensure_store(self, *args, **kwargs):
            raise PaymentProviderError("provider down")

    async def fake_provider(_db):
        return _Failing()

    monkeypatch.setattr(v1, "payment_provider_for", fake_provider)
    merchant = _SimpleMerchant()
    merchant.aba_payway_link = "https://link.payway.com.kh/ABAPAYpe518710Y"
    merchant.aba_payway_status = "active"
    merchant.chamabapay_store_id = "st_live"
    status = await v1.sync_aba_payway_link(
        None,  # type: ignore[arg-type]
        merchant,
        merchant.aba_payway_link,
        external_id="store:abc",
        merchant_name="Main",
        force=True,
    )
    assert status == "error"  # the caller is told the truth...
    assert merchant.aba_payway_status == "active"  # ...but the link keeps working
    assert merchant.chamabapay_store_id == "st_live"


async def test_link_to_exercise_uses_the_currency_that_is_saved() -> None:
    """Test/verify must exercise the riel link, not only the legacy USD column.

    A riel-only merchant was told "save a link" while the till minted KHR from
    the same link, and the test payment was minted in USD, which ChmabaPay
    refuses against a link that settles in riel.
    """
    from app.api import v1

    merchant = _SimpleMerchant()
    merchant.aba_payway_links = {"KHR": {"link": "https://link.payway.com.kh/KHRACCT", "status": "active"}}
    assert v1._link_to_exercise(merchant) == ("https://link.payway.com.kh/KHRACCT", "KHR")

    merchant.aba_payway_links = {
        "USD": {"link": "https://link.payway.com.kh/USDACCT", "status": "active"},
        "KHR": {"link": "https://link.payway.com.kh/KHRACCT", "status": "active"},
    }
    assert v1._link_to_exercise(merchant, preferred_currency="KHR") == ("https://link.payway.com.kh/KHRACCT", "KHR")
    assert v1._link_to_exercise(merchant, preferred_currency="USD") == ("https://link.payway.com.kh/USDACCT", "USD")
    assert v1._link_to_exercise(merchant) == ("https://link.payway.com.kh/USDACCT", "USD")

    empty = _SimpleMerchant()
    assert v1._link_to_exercise(empty) is None


async def test_merchant_account_id_accepts_a_bare_id() -> None:
    """ChmabaPay requires ``merchant_account_id``; a bare id must not drop it."""
    from app.api import v1

    assert v1._aba_link_merchant_account_id("https://link.payway.com.kh/ABAPAYpe518710Y?x=1") == "ABAPAYpe518710Y"
    assert v1._aba_link_merchant_account_id("https://link.payway.com.kh/ABAPAYpe518710Y/") == "ABAPAYpe518710Y"
    assert v1._aba_link_merchant_account_id("ABAPAYpe518710Y") == "ABAPAYpe518710Y"
    assert v1._aba_link_merchant_account_id("") is None


async def test_sync_aba_payway_link_clears_on_empty(monkeypatch) -> None:
    from app.api import v1

    merchant = _SimpleMerchant()
    merchant.aba_payway_link = "https://link.payway.com.kh/OLD"
    merchant.aba_payway_status = "active"
    merchant.chamabapay_store_id = "st_old"
    status = await v1.sync_aba_payway_link(
        None,  # type: ignore[arg-type]
        merchant,
        "",
        external_id="store:abc",
        merchant_name="Main",
    )
    assert status == "none"
    assert merchant.aba_payway_link is None
    assert merchant.chamabapay_store_id is None


async def test_sync_aba_payway_link_unchanged_skips_provider(monkeypatch) -> None:
    from app.api import v1

    fake = _EnsureStoreProvider()

    async def fake_provider(_db):
        return fake

    monkeypatch.setattr(v1, "payment_provider_for", fake_provider)
    merchant = _SimpleMerchant()
    merchant.aba_payway_link = "https://link.payway.com.kh/ABAPAYpe518710Y"
    merchant.aba_payway_status = "active"
    merchant.chamabapay_store_id = "st_existing"
    status = await v1.sync_aba_payway_link(
        None,  # type: ignore[arg-type]
        merchant,
        merchant.aba_payway_link,
        external_id="store:abc",
        merchant_name="Main",
    )
    assert status == "active"
    assert fake.calls == []


async def test_sync_aba_payway_link_force_revalidates_unchanged(monkeypatch) -> None:
    from app.api import v1

    fake = _EnsureStoreProvider()

    async def fake_provider(_db):
        return fake

    monkeypatch.setattr(v1, "payment_provider_for", fake_provider)
    merchant = _SimpleMerchant()
    merchant.aba_payway_link = "https://link.payway.com.kh/ABAPAYpe518710Y"
    merchant.aba_payway_status = "active"
    merchant.chamabapay_store_id = "st_existing"
    status = await v1.sync_aba_payway_link(
        None,  # type: ignore[arg-type]
        merchant,
        merchant.aba_payway_link,
        external_id="store:abc",
        merchant_name="Main",
        force=True,
    )
    assert status == "active"
    assert len(fake.calls) == 1
    assert merchant.chamabapay_store_id == "st_existing"


async def test_sync_aba_payway_link_force_reuses_existing_store_id(monkeypatch) -> None:
    from app.api import v1

    fake = _EnsureStoreProvider()

    async def fake_provider(_db):
        return fake

    monkeypatch.setattr(v1, "payment_provider_for", fake_provider)
    merchant = _SimpleMerchant()
    merchant.aba_payway_link = "https://link.payway.com.kh/ABAPAYpe518710Y"
    merchant.aba_payway_status = "active"
    merchant.chamabapay_store_id = "st_existing"
    status = await v1.sync_aba_payway_link(
        None,  # type: ignore[arg-type]
        merchant,
        merchant.aba_payway_link,
        external_id="store:abc",
        merchant_name="Main",
        force=True,
    )
    assert status == "active"
    assert fake.calls[-1][4] == "st_existing"
    assert merchant.chamabapay_store_id == "st_existing"


async def test_aba_payway_status_message() -> None:
    from app.api import v1

    assert v1.aba_payway_status_message("active") == (True, "Connection verified. KHQR checkout is live.")
    assert v1.aba_payway_status_message("pending")[0] is True
    assert v1.aba_payway_status_message("error")[0] is False
    assert v1.aba_payway_status_message("none")[0] is False


class _FakePayment:
    def __init__(self) -> None:
        self.status = "pending"
        self.external_id = "pay_1"
        self.amount = Decimal("4.95")


class _FakeOrder:
    def __init__(self) -> None:
        self.id = "o1"
        self.status = "payment_pending"
        self.total = Decimal("4.95")
        self.payments = [_FakePayment()]


class _FakeDb:
    def __init__(self) -> None:
        self.committed = False

    async def commit(self) -> None:
        self.committed = True

    async def flush(self) -> None:
        pass

    async def scalar(self, _statement):  # noqa: ANN001 - test double for order_paid_total
        return Decimal("4.95")


class _ReconcileProvider:
    name = "chamabapay"

    def __init__(self, status: str) -> None:
        self._status = status

    async def reconcile(self, payment_id: str):
        return {"status": self._status}


async def test_reconcile_completes_order_when_paid(monkeypatch) -> None:
    from app.api import v1

    async def fake_provider(_db):
        return _ReconcileProvider("PAID")

    calls = {"complete": 0}

    async def fake_complete(_db, order_id, approved_at=None):
        calls["complete"] += 1

    monkeypatch.setattr(v1, "active_payment_provider", fake_provider)
    monkeypatch.setattr(v1, "complete_order", fake_complete)
    db = _FakeDb()
    order = _FakeOrder()
    paid = await v1.reconcile_pending_order_payment(db, order)  # type: ignore[arg-type]
    assert paid is True
    assert order.payments[0].status == "paid"
    assert calls["complete"] == 1
    assert db.committed is True


async def test_reconcile_marks_failed(monkeypatch) -> None:
    from app.api import v1

    async def fake_provider(_db):
        return _ReconcileProvider("FAILED")

    monkeypatch.setattr(v1, "active_payment_provider", fake_provider)
    db = _FakeDb()
    order = _FakeOrder()
    paid = await v1.reconcile_pending_order_payment(db, order)  # type: ignore[arg-type]
    assert paid is False
    assert order.payments[0].status == "failed"
    assert db.committed is True


async def test_reconcile_noop_when_provider_lacks_reconcile(monkeypatch) -> None:
    from app.api import v1

    class _Legacy:
        name = "cutluy"

    async def fake_provider(_db):
        return _Legacy()

    monkeypatch.setattr(v1, "active_payment_provider", fake_provider)
    db = _FakeDb()
    order = _FakeOrder()
    paid = await v1.reconcile_pending_order_payment(db, order)  # type: ignore[arg-type]
    assert paid is False
    assert order.payments[0].status == "pending"
    assert db.committed is False


async def test_reconcile_noop_when_already_paid(monkeypatch) -> None:
    from app.api import v1

    db = _FakeDb()
    order = _FakeOrder()
    order.status = "paid"
    paid = await v1.reconcile_pending_order_payment(db, order)  # type: ignore[arg-type]
    assert paid is False
    assert db.committed is False


async def test_chamabapay_webhook_event_tolerates_extra_fields() -> None:
    from app.schemas import ChmabaPayWebhookEvent

    event = ChmabaPayWebhookEvent.model_validate(
        {
            "id": "evt_1",
            "type": "payment.completed",
            "created": "2026-09-25T00:00:00Z",
            "data": {
                "payment": {
                    "id": "pay_1",
                    "status": "paid",
                    "amount": "4.95",
                    "currency": "USD",
                    "reference_id": "CHM-1",
                    "approved_at": None,
                    "unknown_payment_field": 1,
                },
                "store": {"id": "st_1"},
                "merchant": {"external_id": "store:abc"},
                "financial": {"fee_cents": 0},
            },
            "unknown_event_field": "ignored",
        }
    )
    assert event.data.payment.id == "pay_1"
    assert event.data.payment.status == "paid"
    assert event.data.payment.amount == Decimal("4.95")


class _RecordingClient(ChmabaPayClient):
    def __init__(self, responses: list[dict]) -> None:
        super().__init__(mode="live", api_key="ck_live_test")
        self.requests: list[tuple[str, str, dict | None]] = []
        self._responses = responses

    async def _request(self, method, url, *, json=None):
        self.requests.append((method, url, json))
        return self._responses.pop(0)


async def test_ensure_store_updates_link_when_store_id_known() -> None:
    client = _RecordingClient([{"id": "st_existing", "status": "active", "external_id": "store:abc"}])
    result = await client.ensure_store(
        "store:abc",
        "https://link.payway.com.kh/ABAPAYpe518710Y",
        merchant_account_id="ABAPAYpe518710Y",
        merchant_name="Main",
        store_id="st_existing",
    )
    assert result["id"] == "st_existing"
    assert [method for method, _, _ in client.requests] == ["PUT"]
    assert client.requests[0][1].endswith("/v1/stores/st_existing/link")
    assert client.requests[0][2]["merchant_account_id"] == "ABAPAYpe518710Y"


async def test_ensure_store_updates_existing_external_id_instead_of_duplicating() -> None:
    client = _RecordingClient([
        {"data": [{"id": "st_found", "external_id": "store:abc", "status": "active"}]},
        {"id": "st_found", "status": "active", "external_id": "store:abc"},
    ])
    result = await client.ensure_store(
        "store:abc",
        "https://link.payway.com.kh/ABAPAYpe518710Y",
        merchant_account_id="ABAPAYpe518710Y",
    )
    assert result["id"] == "st_found"
    assert [method for method, _, _ in client.requests] == ["GET", "PUT"]
    assert client.requests[1][1].endswith("/v1/stores/st_found/link")
    assert not any(method == "POST" for method, _, _ in client.requests)


async def test_ensure_store_creates_when_external_id_absent() -> None:
    client = _RecordingClient([
        {"data": []},
        {"id": "st_new", "status": "active", "external_id": "store:new"},
    ])
    result = await client.ensure_store(
        "store:new",
        "https://link.payway.com.kh/ABAPAYpe518710Y",
        merchant_account_id="ABAPAYpe518710Y",
        merchant_name="New",
    )
    assert result["id"] == "st_new"
    assert [method for method, _, _ in client.requests] == ["GET", "POST"]
    assert client.requests[1][2]["external_id"] == "store:new"


async def test_chamabapay_mock_ensure_store_reuses_given_id() -> None:
    client = ChmabaPayClient(mode="mock")
    store = await client.ensure_store("store:abc", "https://link.payway.com.kh/ABAPAYpe518710Y", store_id="st_keep")
    assert store["id"] == "st_keep"


class _FakeHttpResponse:
    def __init__(self, payload, status_code: int = 400) -> None:
        self._payload = payload
        self.status_code = status_code

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


async def test_error_message_surfaces_provider_detail() -> None:
    assert (
        ChmabaPayClient._error_message(_FakeHttpResponse({"detail": "payway_link_invalid"}))
        == "ChmabaPay rejected the request (payway_link_invalid)"
    )
    assert ChmabaPayClient._error_message(_FakeHttpResponse({"detail": [{"loc": ["body"]}]})) == "ChmabaPay request failed (400)"
    assert ChmabaPayClient._error_message(_FakeHttpResponse(ValueError("no json"))) == "ChmabaPay request failed (400)"


async def test_create_payment_requests_hosted_qr() -> None:
    client = _RecordingClient([{"id": "pay_1", "status": "pending", "amount": "0.01", "currency": "USD", "reference_id": "ref", "qr_string": "qr", "checkout_url": None}])
    payment = await client.create_payment(Decimal("0.01"), "ref", idempotency_key="ref", store_ref="st_x")
    assert payment.id == "pay_1"
    method, url, body = client.requests[0]
    assert method == "POST"
    # Pins the whole base URL, not just the tail: ChmabaPay serves the merchant
    # API under /api/v1 and 404s the old bare /v1, so a default that loses /api
    # must fail here rather than as a 502 in production.
    assert url == "https://pay.chmaba.com/api/v1/payments"
    assert body["hosted_qr"] is True
    assert body["store"] == "st_x"


# --- Transport failures -------------------------------------------------------
#
# A timeout used to arrive as "ChmabaPay request failed": the same words as a
# real rejection, so an operator could not tell a slow provider from a refused
# token. These pin the phase in the message and the retry rules: the throwaway
# probe retries once, a real mint never retries.

def _fake_http_client(*, failures: int, failure: Exception, payload: dict | None = None):
    """An httpx.AsyncClient stand-in that fails ``failures`` times, then answers."""

    calls = {"n": 0}
    body = payload if payload is not None else {"qr_md5": "md5", "status": "ok"}

    class _FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_exc) -> bool:
            return False

        async def request(self, *args, **kwargs):
            calls["n"] += 1
            if calls["n"] <= failures:
                raise failure
            return httpx.Response(
                200, json=body, request=httpx.Request("POST", "https://pay.test")
            )

    _FakeClient.calls = calls  # type: ignore[attr-defined]
    return _FakeClient


def _probe_ready(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "chamabapay_internal_probe_token", "probe-token")
    # The retry gap is not what is under test, and a real sleep would slow CI.
    monkeypatch.setattr(chamabapay, "TRANSPORT_RETRY_SECONDS", 0)


async def test_internal_probe_retries_one_transport_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    _probe_ready(monkeypatch)
    fake = _fake_http_client(failures=1, failure=httpx.ConnectError("connection reset"))
    monkeypatch.setattr(chamabapay.httpx, "AsyncClient", fake)
    probe = await ChmabaPayClient(mode="live", api_key="ck_live_test").internal_probe()
    assert probe["qr_md5"] == "md5"
    assert fake.calls["n"] == 2


async def test_internal_probe_names_a_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    _probe_ready(monkeypatch)
    fake = _fake_http_client(failures=99, failure=httpx.ReadTimeout("timed out"))
    monkeypatch.setattr(chamabapay.httpx, "AsyncClient", fake)
    with pytest.raises(PaymentProviderError) as excinfo:
        await ChmabaPayClient(mode="live", api_key="ck_live_test").internal_probe()
    message = str(excinfo.value)
    assert "did not answer within" in message
    assert "ReadTimeout" in message
    # The probe retried once before reporting: one stall is not an outage.
    assert fake.calls["n"] == 2


async def test_internal_probe_rejects_an_empty_body(monkeypatch: pytest.MonkeyPatch) -> None:
    _probe_ready(monkeypatch)
    fake = _fake_http_client(failures=0, failure=RuntimeError("unused"), payload={})
    monkeypatch.setattr(chamabapay.httpx, "AsyncClient", fake)
    with pytest.raises(PaymentProviderError) as excinfo:
        await ChmabaPayClient(mode="live", api_key="ck_live_test").internal_probe()
    assert "without a body" in str(excinfo.value)


async def test_create_payment_never_retries_a_transport_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _fake_http_client(failures=99, failure=httpx.ConnectError("refused"))
    monkeypatch.setattr(chamabapay.httpx, "AsyncClient", fake)
    with pytest.raises(PaymentProviderError) as excinfo:
        await ChmabaPayClient(mode="live", api_key="ck_live_test").create_payment(
            Decimal("1.00"), "ref", store_ref="st_x"
        )
    # A duplicate charge is worse than a failed one, so the mint path reports the
    # first failure instead of trying again.
    assert "ConnectError" in str(excinfo.value)
    assert fake.calls["n"] == 1


async def test_unreadable_body_is_reported_as_such(monkeypatch: pytest.MonkeyPatch) -> None:
    class _NotJson:
        def __init__(self, *args, **kwargs) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_exc) -> bool:
            return False

        async def request(self, *args, **kwargs):
            return httpx.Response(
                200,
                content=b"<html>gateway</html>",
                request=httpx.Request("POST", "https://pay.test"),
            )

    monkeypatch.setattr(chamabapay.httpx, "AsyncClient", _NotJson)
    with pytest.raises(PaymentProviderError) as excinfo:
        await ChmabaPayClient(mode="live", api_key="ck_live_test").create_payment(
            Decimal("1.00"), "ref", store_ref="st_x"
        )
    assert "unreadable body" in str(excinfo.value)
