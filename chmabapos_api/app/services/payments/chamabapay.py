from __future__ import annotations

import asyncio
import uuid
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import httpx

from app.config import settings
from app.services.payments.base import PaymentProviderError, ProviderPayment

API_VERSION = "v1"

# One ceiling for every ChmabaPay call. It is named rather than inline so the
# failure message can say what it was: "did not answer within 15s" tells an
# operator more than a bare "request failed" does.
REQUEST_TIMEOUT_SECONDS = 15
# The internal probe mints a throwaway QR and writes no payment row, so repeating
# it is safe and a single connect blip must not page as an outage. A real mint
# (``create_payment``) is never retried here: a duplicate charge is worse than a
# failed one, and ChmabaPay's own idempotency key is the only retry authority.
PROBE_ATTEMPTS = 2
TRANSPORT_RETRY_SECONDS = 0.5


class PaymentProviderUnavailable(PaymentProviderError):
    """The provider did not answer, or answered with something unusable.

    Separate from a plain :class:`PaymentProviderError` because the caller may
    retry this one: no request reached the provider's logic, so nothing was
    created, charged or activated.
    """


# Currencies with no subunit. The riel is the one that matters: an ABA PayWay link
# settles in USD or KHR, and a KHR amount is a whole number of riel - the provider
# refuses a fractional one with ``khr_amount_must_be_whole`` rather than rounding it.
WHOLE_UNIT_CURRENCIES = frozenset({"KHR"})


def quantize_amount(amount: Decimal, currency: str) -> Decimal:
    """The amount in the shape the currency allows: whole riel, else two decimals."""
    step = Decimal("1") if str(currency or "USD").upper() in WHOLE_UNIT_CURRENCIES else Decimal("0.01")
    return Decimal(amount).quantize(step, rounding=ROUND_HALF_UP)


def payment_body(
    *,
    amount_str: str,
    reference_id: str,
    idempotency_key: str | None,
    store_ref: str,
    currency: str,
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """The ``POST /payments`` body.

    Built here rather than inline so the currency it sends is directly testable. A
    provider that silently ignored the field would look like riel support while
    charging dollars - the one outcome this change exists to prevent.
    """
    body: dict[str, Any] = {
        "amount": amount_str,
        "reference_id": reference_id,
        "idempotency_key": idempotency_key or reference_id,
        "store": store_ref,
        "currency": str(currency or "USD").upper(),
        "hosted_qr": True,
    }
    if metadata:
        body["metadata"] = metadata
    return body


class ChmabaPayClient:
    """Adapter for the ChmabaPay payments API (https://pay.chmaba.com).

    ``mock`` mode is a local fake used by development and tests because
    ChmabaPay has no sandbox; only ``live`` calls the real API. One API key
    authenticates every store on the account. Merchant funds settle to each
    store's own ABA PayWay link; plan fees use the platform's internal store.
    """

    name = "chamabapay"

    def __init__(self, *, mode: str | None = None, api_url: str | None = None, api_key: str | None = None) -> None:
        self.mode = mode or settings.chamabapay_mode
        self.api_url = (api_url or settings.chamabapay_api_url).rstrip("/")
        self.api_key = settings.chamabapay_api_key if api_key is None else api_key

    def _headers(self, *, token: str | None = None) -> dict[str, str]:
        bearer = token or self.api_key
        if not bearer:
            raise PaymentProviderError("ChmabaPay API key is required when ChmabaPay mode is live")
        return {"Authorization": f"Bearer {bearer}", "Content-Type": "application/json"}

    async def create_payment(
        self,
        amount: Decimal,
        reference_id: str,
        *,
        idempotency_key: str | None = None,
        store_ref: str | None = None,
        metadata: dict[str, Any] | None = None,
        currency: str = "USD",
    ) -> ProviderPayment:
        # KHR has no subunit, so a riel amount is rounded to a whole number here,
        # rather than being refused at the provider (``khr_amount_must_be_whole``).
        amount_str = str(quantize_amount(amount, currency))
        if self.mode == "mock":
            payment_id = f"mock_{uuid.uuid4().hex}"
            return ProviderPayment(
                provider=self.name,
                id=payment_id,
                status="pending",
                amount=Decimal(amount_str),
                currency=currency,
                reference_id=reference_id,
                qr_string=f"chamaba-mock-khqr-{payment_id}",
                # Relative, so the shopper's browser resolves it against whatever origin they
                # are on and its /api proxy reaches this API. The old absolute
                # "http://localhost:8000" only worked if the API happened to be on 8000.
                checkout_url=f"/api/v1/mock/chamabapay/{payment_id}",
                metadata=metadata or {},
            )
        if not store_ref:
            raise PaymentProviderError("ChmabaPay requires a store id (or merchant external id) to create a payment")
        body = payment_body(
            amount_str=amount_str,
            reference_id=reference_id,
            idempotency_key=idempotency_key,
            store_ref=store_ref,
            currency=currency,
            metadata=metadata,
        )
        data = await self._request("POST", f"{self.api_url}/{API_VERSION}/payments", json=body)
        return self._to_payment(data, amount=Decimal(amount_str), reference_id=reference_id, metadata=metadata)

    async def ensure_store(
        self,
        external_id: str,
        raw_link: str,
        *,
        merchant_account_id: str | None = None,
        merchant_name: str | None = None,
        store_id: str | None = None,
        currency: str = "USD",
    ) -> dict[str, Any]:
        """Register (or attach a link to) the ChmabaPay store for a merchant.

        Idempotent: when the store is already known (``store_id``) or already
        exists on ChmabaPay for ``external_id``, the link is updated in place via
        ``PUT /v1/stores/{id}/link`` instead of ``POST /v1/stores`` — which would
        violate ChmabaPay's unique ``external_id`` constraint. Returns the store
        payload including its ``st_…`` id and ``status``.
        """
        if self.mode == "mock":
            return {"id": store_id or f"st_mock_{uuid.uuid4().hex[:12]}", "status": "active", "external_id": external_id}
        link: dict[str, Any] = {"raw_link": raw_link, "currency": str(currency or "USD").upper()}
        if merchant_account_id:
            link["merchant_account_id"] = merchant_account_id
        if merchant_name:
            link["merchant_name"] = merchant_name
        resolved_id = store_id or await self._find_store_id(external_id)
        if resolved_id:
            return await self._request(
                "PUT",
                f"{self.api_url}/{API_VERSION}/stores/{resolved_id}/link",
                json=link,
            )
        return await self._request(
            "POST",
            f"{self.api_url}/{API_VERSION}/stores",
            json={"name": merchant_name or external_id, "external_id": external_id, "link": link},
        )

    async def _find_store_id(self, external_id: str) -> str | None:
        """Return the ChmabaPay store id already registered for ``external_id``, if any."""
        for store in await self.list_stores():
            if store.get("external_id") == external_id and store.get("id"):
                return str(store["id"])
        return None

    async def reconcile(self, payment_public_id: str) -> dict[str, Any]:
        """Authoritative status for a payment (covers late/expired settlement)."""
        if self.mode == "mock":
            return {"status": "PENDING", "source": None}
        return await self._request("GET", f"{self.api_url}/{API_VERSION}/transactions/check-status/{payment_public_id}")

    async def list_stores(self) -> list[dict[str, Any]]:
        """List every store on the account (used to find the platform store)."""
        if self.mode == "mock":
            return [{"id": "st_mock_platform", "is_internal": True, "status": "active"}]
        data = await self._request("GET", f"{self.api_url}/{API_VERSION}/stores")
        if isinstance(data, dict):
            rows = data.get("data") or []
        else:
            rows = data if isinstance(data, list) else []
        return [row for row in rows if isinstance(row, dict)]

    async def internal_probe(
        self,
        *,
        amount: Decimal = Decimal("0.10"),
        currency: str = "USD",
        hosted_qr: bool = True,
    ) -> dict[str, Any]:
        """Mint a test QR through ChmabaPay's internal probe, writing no payment.

        The endpoint is scoped to the platform's own store and ignores any store
        id a caller sends, so a health check can never land in a merchant's
        history or fire a ``payment.expired`` webhook. ``hosted_qr`` still
        exercises ABA's real mint path; false keeps the check on ChmabaPay's own
        encoder and makes no outbound call to ABA.
        """
        if self.mode == "mock":
            return {
                "status": "ok",
                "store": "st_mock_platform",
                "currency": str(currency or "USD").upper(),
                "amount": str(quantize_amount(amount, currency)),
                "hosted": hosted_qr,
                "qr_md5": "mock",
                "expires_at": None,
            }
        token = (settings.chamabapay_internal_probe_token or "").strip()
        if not token:
            raise PaymentProviderError(
                "ChmabaPay internal probe token is not configured "
                "(CHAMABAPAY_INTERNAL_PROBE_TOKEN)"
            )
        data = await self._request(
            "POST",
            f"{self.api_url}/{API_VERSION}/internal/payment-probe",
            json={
                "amount": str(quantize_amount(amount, currency)),
                "currency": str(currency or "USD").upper(),
                "hosted_qr": hosted_qr,
            },
            token=token,
            retries=PROBE_ATTEMPTS - 1,
        )
        # A 200 with no body would otherwise read as a pass: every field below is
        # optional, so the check would announce a mint it never saw.
        if not isinstance(data, dict) or not data:
            raise PaymentProviderUnavailable(
                "ChmabaPay's internal probe answered 200 without a body"
            )
        return data

    async def _request(
        self,
        method: str,
        url: str,
        *,
        json: Any = None,
        token: str | None = None,
        retries: int = 0,
    ) -> dict[str, Any]:
        """Call ChmabaPay, naming the phase that failed.

        ``retries`` is opt-in and used only by the internal probe. A timeout used
        to arrive as a bare "ChmabaPay request failed", which read exactly like a
        real rejection while hiding whether the provider was slow, unreachable or
        answering with something that was not JSON.
        """
        for attempt in range(retries + 1):
            try:
                async with httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS) as client:
                    response = await client.request(
                        method, url, headers=self._headers(token=token), json=json
                    )
                    response.raise_for_status()
                    return response.json()
            except httpx.HTTPStatusError as exc:
                # A rejection is the provider's answer; repeating it only repeats
                # the rejection, so it is never retried.
                raise PaymentProviderError(self._error_message(exc.response)) from exc
            except (httpx.HTTPError, ValueError) as exc:
                error = self._transport_message(exc)
                if attempt >= retries:
                    raise error from exc
                await asyncio.sleep(TRANSPORT_RETRY_SECONDS)

    @staticmethod
    def _transport_message(exc: Exception) -> PaymentProviderUnavailable:
        if isinstance(exc, httpx.TimeoutException):
            return PaymentProviderUnavailable(
                f"ChmabaPay did not answer within {REQUEST_TIMEOUT_SECONDS}s "
                f"({exc.__class__.__name__})"
            )
        if isinstance(exc, ValueError):
            return PaymentProviderUnavailable(
                "ChmabaPay answered with an unreadable body (not JSON)"
            )
        return PaymentProviderUnavailable(
            f"ChmabaPay request failed ({exc.__class__.__name__}: {exc})"[:300]
        )

    @staticmethod
    def _error_message(response: httpx.Response) -> str:
        try:
            body = response.json()
        except ValueError:
            body = None
        detail = body.get("detail") if isinstance(body, dict) else None
        if isinstance(detail, str) and detail:
            return f"ChmabaPay rejected the request ({detail})"
        return f"ChmabaPay request failed ({response.status_code})"

    def _to_payment(
        self,
        data: dict[str, Any],
        *,
        amount: Decimal,
        reference_id: str,
        metadata: dict[str, Any] | None,
    ) -> ProviderPayment:
        return ProviderPayment(
            provider=self.name,
            id=str(data.get("id", "")),
            status=data.get("status", "pending"),
            amount=Decimal(str(data.get("amount", amount))),
            currency=data.get("currency", "USD"),
            reference_id=data.get("reference_id", reference_id),
            qr_string=data.get("qr_string"),
            checkout_url=data.get("checkout_url"),
            expires_at=data.get("expires_at"),
            metadata=metadata or {},
        )
