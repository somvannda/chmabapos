from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field, field_validator, model_validator

from app.config import settings
from app.features import FEATURE_CATALOG, derive_plan_marketing_features
from app.support_content import ALL_ROLES
from app.storefront import ACCENT_KEYS, store_open_state
from app.verticals import COMPANY_VERTICALS


PRODUCT_UNITS = {"each", "kg", "g", "l", "ml", "pack", "box", "dozen"}
# Cosmetic grade ladder for used / refurbished electronics. "parts" marks a unit
# sold for repair/refurbishment. ``None`` means the unit is unassessed.
SERIAL_CONDITION_GRADES = {"premium", "excellent", "good", "fair", "parts"}

# Company-wide display formats. An empty string means "use the device default",
# which keeps merchant data looking the same until they explicitly choose one.
DATE_FORMAT_VALUES = ("", "DD/MM/YYYY", "MM/DD/YYYY", "YYYY-MM-DD", "D MMM YYYY")
TIME_FORMAT_VALUES = ("", "12h", "24h")


def normalize_condition_grade(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip().lower()
    if not cleaned:
        return None
    if cleaned not in SERIAL_CONDITION_GRADES:
        raise ValueError("condition_grade must be one of: " + ", ".join(sorted(SERIAL_CONDITION_GRADES)))
    return cleaned


class APIModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class HealthDependenciesRead(APIModel):
    """Counts from the last platform sweep, safe to expose unauthenticated.

    Names nothing: ``/health`` is public and which tenant's payment link is
    broken is not public information.
    """

    overall: str = "unknown"
    down: int = 0
    degraded: int = 0
    checks: int = 0


class HealthResponse(APIModel):
    status: str
    service: str
    version: str
    database: str
    dependencies: HealthDependenciesRead | None = None


class PublicStatsRead(APIModel):
    """Aggregate platform figures shown on the public marketing site.

    Counts cover the whole platform; ``value_processed`` is the net
    (paid sales minus refunds) for the busiest single currency so mixed
    currencies are never summed together.
    """

    active_stores: int
    completed_sales: int
    value_processed: Decimal
    currency_code: str
    active_products: int


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=8, max_length=128)
    # Cloudflare Turnstile token from the sign-up widget. Optional at the schema
    # level so deployments without keys (and the test suite) still work; the
    # endpoint rejects a missing token only when Turnstile is configured.
    turnstile_token: str | None = Field(default=None, max_length=4096)


class RegisterResponse(APIModel):
    user: "UserRead"
    message: str
    # Opaque handle for the pending code. The client sends it back with the
    # emailed code so verification is bound to this account, not to the global
    # six-digit space.
    verification_id: UUID | None = None
    dev_verification_token: str | None = None
    mailhog_url: str | None = None


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=6, max_length=64)
    # Required in production. Optional at the schema level only so the existing
    # test/dev suites can still exercise the legacy path.
    verification_id: UUID | None = None


class ResendVerificationRequest(BaseModel):
    email: EmailStr
    turnstile_token: str | None = Field(default=None, max_length=4096)


class ResendVerificationResponse(APIModel):
    message: str
    verification_id: UUID | None = None
    dev_verification_token: str | None = None
    mailhog_url: str | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    remember_me: bool = False
    turnstile_token: str | None = Field(default=None, max_length=4096)


class GoogleSignInRequest(BaseModel):
    id_token: str = Field(min_length=1, max_length=4096)
    # Mirrors LoginRequest.remember_me: when true the issued token uses the
    # longer jwt_remember_ttl_minutes so a Google sign-in can stay signed in.
    remember_me: bool = False


class ProfileUpdateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


class PasswordResetRequest(BaseModel):
    email: EmailStr
    turnstile_token: str | None = Field(default=None, max_length=4096)


class PasswordResetConfirmRequest(BaseModel):
    token: str = Field(min_length=20)
    password: str = Field(min_length=8, max_length=128)


class PasswordResetTokenRequest(BaseModel):
    token: str = Field(min_length=20)


class TokenResponse(APIModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: "UserRead"


class GoogleAuthResponse(TokenResponse):
    is_new_user: bool = False


class UserRead(APIModel):
    id: UUID
    email: EmailStr
    full_name: str
    is_active: bool
    is_email_verified: bool
    platform_role: str | None = None
    preferences: dict | None = None
    created_at: datetime


class PreferencesUpdateRequest(BaseModel):
    preferences: dict


class CurrencyRead(APIModel):
    code: str
    name: str
    symbol: str
    decimal_places: int
    is_active: bool


def normalize_aba_payway_link(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if not cleaned.startswith(("http://", "https://")):
        raise ValueError("Payment link must start with https://")
    if len(cleaned) > 255:
        raise ValueError("Payment link is too long (max 255 characters)")
    return cleaned


class PlanRead(APIModel):
    code: str
    name: str
    monthly_price: Decimal
    max_stores: int
    max_members: int
    transaction_limit: int
    description: str | None = None
    capabilities: dict[str, bool] = Field(default_factory=dict)
    marketing_features: list[str] = Field(default_factory=list)
    is_active: bool

    @model_validator(mode="after")
    def _derive_marketing_features(self) -> "PlanRead":
        self.marketing_features = derive_plan_marketing_features(
            max_stores=self.max_stores,
            max_members=self.max_members,
            transaction_limit=self.transaction_limit,
            capabilities=self.capabilities,
            monthly_price=self.monthly_price,
        )
        return self


class PlanFeatureRead(APIModel):
    """One billable capability the plan editor can toggle."""

    key: str
    label: str


class StoreRead(APIModel):
    id: UUID
    company_id: UUID
    name: str
    # Public storefront path segment; None until the store gets a slug.
    slug: str | None = None
    address: str | None
    phone: str | None
    email: str | None
    timezone: str
    currency_code: str
    service_tax_rate: Decimal = Decimal("10.00")
    preferences: dict[str, Any] | None = None
    aba_payway_link: str | None = None
    aba_payway_status: str = "none"
    # One entry per currency ("USD", "KHR"), each {link, status}. The USD columns
    # above are the legacy view, kept in step until every reader uses this.
    aba_payway_links: dict[str, dict] | None = None
    public_order_enabled: bool = False
    public_order_token: str | None = None
    # Branding bag, passed through as stored so an older row always renders.
    storefront: dict[str, Any] | None = None
    listed_in_directory: bool = False
    is_active: bool
    created_at: datetime

    @computed_field
    @property
    def is_open(self) -> bool | None:
        """Whether the public page is open right now, by the store's own hours.

        Computed here rather than in the browser so a merchant's settings row and
        what a shopper actually sees cannot disagree, and so the timezone rules
        stay in one place (``app/storefront.py``). ``None`` means no hours are
        published - the same "unknowable" answer the storefront renders by
        omitting the badge rather than guessing.
        """
        return store_open_state(self.storefront, self.timezone)


class SessionPolicyRead(APIModel):
    """Effective sign-in session policy for the caller's company."""

    company_ttl_minutes: int | None = None
    default_ttl_minutes: int
    max_ttl_minutes: int


class SessionPolicyUpdateRequest(BaseModel):
    # ``None`` clears the company override and reverts to the platform default.
    ttl_minutes: int | None = Field(default=None, ge=1)


class CompanyRead(APIModel):
    id: UUID
    name: str
    # Public storefront path segment; None until the company gets a slug.
    slug: str | None = None
    country: str
    vertical: str = "general"
    tax_id: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    address: str | None = None
    default_currency_code: str
    aba_payway_link: str | None = None
    aba_payway_status: str = "none"
    # One entry per currency ("USD", "KHR"), each {link, status}. The USD columns
    # above are the legacy view, kept in step until every reader uses this.
    aba_payway_links: dict[str, dict] | None = None
    # Merchant-chosen display formats (see Company.settings). Empty = device default.
    date_format: str = ""
    time_format: str = ""
    # Named receipt layout templates shared across every store in the workspace.
    receipt_templates: dict[str, list[dict]] = Field(default_factory=dict)
    receipt_active_template: str = ""
    receipt_default_template: str = ""
    receipt_preferences: dict[str, Any] = Field(default_factory=dict)
    buyback_receipt_templates: dict[str, list[dict]] = Field(default_factory=dict)
    buyback_receipt_active_template: str = ""
    buyback_receipt_default_template: str = ""
    buyback_receipt_preferences: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class PaymentLinkVerificationRead(APIModel):
    scope: str
    id: UUID
    aba_payway_link: str | None = None
    aba_payway_status: str
    ok: bool
    message: str


class PaymentLinkTestScanRead(APIModel):
    scope: str
    qr_string: str
    checkout_url: str | None = None
    payment_public_id: str
    amount: str
    currency: str
    expires_at: str | None = None


class PaymentLinkTestScanStatusRequest(BaseModel):
    payment_public_id: str = Field(min_length=1, max_length=255)


class PaymentLinkTestScanStatusRead(APIModel):
    scope: str
    status: str
    paid: bool
    # Set once a paid test scan auto-activates the link (see _test_scan_status).
    aba_payway_status: str | None = None


class SubscriptionRead(APIModel):
    id: UUID
    company_id: UUID
    plan_code: str
    billing_cycle: str
    status: str
    starts_at: datetime
    ends_at: datetime | None
    scheduled_plan_code: str | None = None
    scheduled_store_ids: list[str] | None = None
    scheduled_member_ids: list[str] | None = None
    # Last moment already paid for, including a queued successor period. When
    # this is later than ``ends_at`` there is no renewal due yet.
    paid_through: datetime | None = None
    # The terms actually in force for this paid period. They can differ from the
    # live plan catalogue after an admin edit; the UI must show these.
    effective_plan: PlanRead | None = None

    def _grace_deadline(self) -> datetime | None:
        """``ends_at`` + grace for an active paid plan; ``None`` otherwise."""
        if self.status != "active" or self.ends_at is None:
            return None
        ends = self.ends_at if self.ends_at.tzinfo else self.ends_at.replace(tzinfo=timezone.utc)
        return ends + timedelta(hours=settings.billing_grace_hours)

    @computed_field
    @property
    def grace_ends_at(self) -> datetime | None:
        """Moment the plan truly stops being usable: ``ends_at`` + grace."""
        return self._grace_deadline()

    @computed_field
    @property
    def in_grace(self) -> bool:
        """True while a paid plan is past ``ends_at`` but still inside grace."""
        deadline = self._grace_deadline()
        if deadline is None:
            return False
        ends = self.ends_at if self.ends_at.tzinfo else self.ends_at.replace(tzinfo=timezone.utc)  # type: ignore[union-attr]
        return ends < datetime.now(timezone.utc) < deadline


class WorkspaceSetupRequest(BaseModel):
    company_name: str = Field(min_length=2, max_length=180)
    store_name: str = Field(min_length=2, max_length=180)
    country: str = Field(default="Cambodia", min_length=2, max_length=80)
    currency_code: str = Field(default="USD", min_length=3, max_length=3)
    vertical: str = Field(default="general", max_length=20)
    store_address: str | None = Field(default=None, max_length=255)
    store_phone: str | None = Field(default=None, max_length=40)
    timezone: str = Field(default="Asia/Phnom_Penh", max_length=80)
    plan_code: str = Field(default="free", max_length=20)
    billing_cycle: str = Field(default="monthly", max_length=20)
    # Onboarding goal answers. Bands mirror app/billing.py; capability answers
    # are capability keys the merchant opted into on top of their business type.
    store_count_band: str = Field(default="1", max_length=10)
    team_size_band: str = Field(default="1", max_length=10)
    capability_answers: list[str] = Field(default_factory=list)

    @field_validator("currency_code", mode="after")
    @classmethod
    def uppercase_currency(cls, value: str) -> str:
        return value.upper()

    @field_validator("plan_code", mode="after")
    @classmethod
    def lowercase_plan(cls, value: str) -> str:
        return value.lower()

    @field_validator("vertical", mode="after")
    @classmethod
    def validate_vertical(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if cleaned not in COMPANY_VERTICALS:
            raise ValueError(f"vertical must be one of {sorted(COMPANY_VERTICALS)}")
        return cleaned


class WorkspaceRead(APIModel):
    company: CompanyRead
    store: StoreRead
    subscription: SubscriptionRead
    membership_role: str
    billing_payment: dict[str, Any] | None = None
    # Feature packs the store's business type enables (see app/verticals.py).
    # Drives which catalog/POS fields the UI surfaces first; never a hard gate.
    capabilities: list[str] = Field(default_factory=list)
    # The business type's own packs before per-store overrides. Lets the client
    # label each pack and offer "reset to business-type defaults" without
    # duplicating the vertical -> packs mapping.
    capability_defaults: list[str] = Field(default_factory=list)
    # The effective plan's enabled feature keys (see app/features.py). Lets the
    # POS hide plan-gated surfaces instead of showing them and hitting a 403.
    plan_features: list[str] = Field(default_factory=list)
    # The caller's resolved permission keys (see app/permissions.py). Drives the
    # permission-aware UI as the fixed role checks are progressively replaced.
    permissions: list[str] = Field(default_factory=list)


class WorkspaceMembershipRead(APIModel):
    company_id: UUID
    name: str
    role: str
    is_current: bool = False


class WorkspaceSwitchRequest(BaseModel):
    company_id: UUID


class PermissionRead(BaseModel):
    key: str
    label: str
    group: str


class RoleRead(APIModel):
    id: UUID
    key: str
    name: str
    is_system: bool
    permissions: list[str] = Field(default_factory=list)


class RoleCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    permissions: list[str] = Field(default_factory=list)


class RoleUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    permissions: list[str] | None = None


class CompanyUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=180)
    # Public storefront address. Renaming keeps the old slug redirectable.
    slug: str | None = Field(default=None, max_length=50)
    country: str | None = Field(default=None, min_length=2, max_length=80)
    tax_id: str | None = Field(default=None, max_length=80)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=40)
    address: str | None = Field(default=None, max_length=255)
    vertical: str | None = Field(default=None, max_length=20)
    default_currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    aba_payway_link: str | None = Field(default=None, max_length=255)
    # Save links per currency in one call: {"USD": "https://…", "KHR": "https://…"}.
    # A currency omitted here is left alone; send null to remove one.
    aba_payway_links: dict[str, str | None] | None = None
    # Display formats applied across the app and printed receipts.
    date_format: str | None = None
    time_format: str | None = None
    # Named receipt layout templates shared across stores. Send the whole map to
    # replace it, or an empty map to clear it back to the built-in fallback.
    receipt_templates: dict[str, list[dict]] | None = None
    receipt_active_template: str | None = None
    receipt_default_template: str | None = None
    receipt_preferences: dict[str, Any] | None = None
    buyback_receipt_templates: dict[str, list[dict]] | None = None
    buyback_receipt_active_template: str | None = None
    buyback_receipt_default_template: str | None = None
    buyback_receipt_preferences: dict[str, Any] | None = None

    @field_validator("date_format", mode="after")
    @classmethod
    def validate_date_format(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if cleaned == "":
            return ""
        if cleaned not in DATE_FORMAT_VALUES:
            raise ValueError("date_format must be one of: " + ", ".join(item for item in DATE_FORMAT_VALUES if item))
        return cleaned

    @field_validator("time_format", mode="after")
    @classmethod
    def validate_time_format(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if cleaned == "":
            return ""
        if cleaned not in TIME_FORMAT_VALUES:
            raise ValueError("time_format must be one of: " + ", ".join(item for item in TIME_FORMAT_VALUES if item))
        return cleaned

    @field_validator("vertical", mode="after")
    @classmethod
    def validate_vertical(cls, value: str | None) -> str | None:
        if value is not None and value not in COMPANY_VERTICALS:
            raise ValueError(f"vertical must be one of {sorted(COMPANY_VERTICALS)}")
        return value

    @field_validator("default_currency_code", mode="after")
    @classmethod
    def uppercase_currency(cls, value: str | None) -> str | None:
        return value.upper() if value else value

    @field_validator("aba_payway_link", mode="before")
    @classmethod
    def clean_aba_payway_link(cls, value: str | None) -> str | None:
        return normalize_aba_payway_link(value)


class ExchangeRateCreateRequest(BaseModel):
    base_currency_code: str = Field(min_length=3, max_length=3)
    quote_currency_code: str = Field(min_length=3, max_length=3)
    rate: Decimal = Field(gt=0, max_digits=20, decimal_places=8)
    effective_from: datetime | None = None

    @field_validator("base_currency_code", "quote_currency_code", mode="after")
    @classmethod
    def uppercase_currency(cls, value: str) -> str:
        return value.upper()


class ExchangeRateRead(APIModel):
    id: UUID
    company_id: UUID
    base_currency_code: str
    quote_currency_code: str
    rate: Decimal
    effective_from: datetime
    created_by: UUID
    created_at: datetime
    is_active: bool


class ExchangeRateUpdateRequest(BaseModel):
    is_active: bool


class ExchangeQuoteRead(APIModel):
    base_currency_code: str
    quote_currency_code: str
    rate: Decimal
    amount: Decimal
    converted_amount: Decimal
    quote_decimal_places: int


# Storefront branding. Merchants choose an accent *preset*, never a raw colour,
# so a store page cannot be published with unreadable contrast (app/storefront.py).
_STOREFRONT_SOCIALS = {"facebook", "instagram", "telegram", "tiktok"}
_STOREFRONT_POLICIES = {"returns", "delivery", "privacy"}


class StorefrontHoursInput(BaseModel):
    day: Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
    open: str = "09:00"
    close: str = "21:00"
    closed: bool = False

    @field_validator("open", "close", mode="after")
    @classmethod
    def _normalise_time(cls, value: str) -> str:
        parts = (value or "").strip().split(":")
        if len(parts) != 2 or not all(part.isdigit() for part in parts):
            raise ValueError("Time must be HH:MM")
        hours, minutes = int(parts[0]), int(parts[1])
        if not (0 <= hours <= 23 and 0 <= minutes <= 59):
            raise ValueError("Time must be a valid 24-hour time")
        return f"{hours:02d}:{minutes:02d}"


class StorefrontDisplayInput(BaseModel):
    """Which product fields a store publishes on its public page.

    What a shop wants to show differs by trade - a phone shop lives on specs, a cafe
    on none of this - so it is the owner's decision rather than a fixed shape, the
    same way receipts are configured.

    Every field defaults to off. Nothing that was private yesterday becomes public
    because a new build deployed; switching one on is always a deliberate act.
    Description and variants are not listed because the storefront has always shown
    them and they stay shown.
    """

    sku: bool = False
    brand: bool = False
    unit: bool = False
    barcode: bool = False
    attributes: bool = False
    # Masked ("AB******789"), never in full - see app/serial_masking.py.
    serials: bool = False


class StorefrontSettingsInput(BaseModel):
    """Branding a merchant sets for their public store page.

    Strict on the way in — an unknown preset, a malformed time or an unknown
    social network is rejected — but stored as a plain dict, so the read path
    stays permissive and a store page can never fail on data that was valid when
    it was saved.
    """

    tagline: str | None = Field(default=None, max_length=140)
    accent: str | None = Field(default=None, max_length=24)
    logo: str | None = Field(default=None, max_length=500)
    cover: str | None = Field(default=None, max_length=500)
    banner: str | None = Field(default=None, max_length=160)
    accept_orders: bool = True
    socials: dict[str, str] = Field(default_factory=dict)
    policies: dict[str, str] = Field(default_factory=dict)
    hours: list[StorefrontHoursInput] = Field(default_factory=list, max_length=7)
    # Which extra product fields this store publishes. Absent means the defaults
    # above, so a store that never touches it keeps showing what it always did.
    display: StorefrontDisplayInput | None = None

    @field_validator("accent", mode="after")
    @classmethod
    def _known_accent(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if cleaned and cleaned not in ACCENT_KEYS:
            raise ValueError(f"accent must be one of {', '.join(ACCENT_KEYS)}")
        return cleaned or None

    @field_validator("socials", mode="after")
    @classmethod
    def _known_socials(cls, value: dict[str, str]) -> dict[str, str]:
        cleaned: dict[str, str] = {}
        for key, raw in (value or {}).items():
            name = (key or "").strip().lower()
            if name not in _STOREFRONT_SOCIALS:
                raise ValueError(f"socials may only contain {', '.join(sorted(_STOREFRONT_SOCIALS))}")
            if raw and raw.strip():
                cleaned[name] = raw.strip()[:200]
        return cleaned

    @field_validator("policies", mode="after")
    @classmethod
    def _known_policies(cls, value: dict[str, str]) -> dict[str, str]:
        cleaned: dict[str, str] = {}
        for key, raw in (value or {}).items():
            name = (key or "").strip().lower()
            if name not in _STOREFRONT_POLICIES:
                raise ValueError(f"policies may only contain {', '.join(sorted(_STOREFRONT_POLICIES))}")
            if raw and raw.strip():
                cleaned[name] = raw.strip()[:600]
        return cleaned

    @model_validator(mode="after")
    def _unique_days(self) -> StorefrontSettingsInput:
        seen: set[str] = set()
        for entry in self.hours:
            if entry.day in seen:
                raise ValueError("hours may only list each day once")
            seen.add(entry.day)
        return self


class StorefrontAccentRead(APIModel):
    """One accent preset offered to merchants (see app/storefront.py)."""

    key: str
    label: str
    brand: str
    brand_soft: str


class StoreCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    # Optional public storefront address; generated from the name when omitted.
    slug: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=180)
    timezone: str = Field(default="Asia/Phnom_Penh", max_length=80)
    currency_code: str = Field(default="USD", min_length=3, max_length=3)
    service_tax_rate: Decimal = Field(default=Decimal("10.00"), ge=0, le=100, max_digits=5, decimal_places=2)
    # Opt in to the public directory at creation. Omitted or null keeps the
    # column default (off): the Add store form pre-ticks this for shop types that
    # want discovery, but only the merchant's tick is ever trusted.
    listed_in_directory: bool | None = None

    @field_validator("currency_code", mode="after")
    @classmethod
    def uppercase_currency(cls, value: str) -> str:
        return value.upper()


class StoreUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=180)
    # Public storefront address. Renaming keeps the old slug redirectable.
    slug: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=180)
    timezone: str | None = Field(default=None, max_length=80)
    currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    service_tax_rate: Decimal | None = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)
    preferences: dict[str, Any] | None = None
    aba_payway_link: str | None = Field(default=None, max_length=255)
    # Save links per currency in one call: {"USD": "https://…", "KHR": "https://…"}.
    # A currency omitted here is left alone; send null to remove one.
    aba_payway_links: dict[str, str | None] | None = None
    # Storefront branding and policy. Validated on the way in, stored as a whole.
    storefront: StorefrontSettingsInput | None = None
    # Opt in or out of the public directory.
    listed_in_directory: bool | None = None
    is_active: bool | None = None

    @field_validator("currency_code", mode="after")
    @classmethod
    def uppercase_currency(cls, value: str | None) -> str | None:
        return value.upper() if value else value

    @field_validator("aba_payway_link", mode="before")
    @classmethod
    def clean_aba_payway_link(cls, value: str | None) -> str | None:
        return normalize_aba_payway_link(value)


class CategoryUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    is_active: bool | None = None


class CategoryCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    parent_id: UUID | None = None


class CategoryRead(APIModel):
    id: UUID
    company_id: UUID
    parent_id: UUID | None
    name: str
    is_active: bool
    created_at: datetime


class ProductCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    sku: str = Field(min_length=1, max_length=80)
    price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    cost_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    tax_rate: Decimal | None = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)
    category_id: UUID | None = None
    description: str | None = Field(default=None, max_length=4000)
    image: str | None = Field(default=None, max_length=500)
    barcode: str | None = Field(default=None, max_length=80)
    brand: str | None = Field(default=None, max_length=120)
    unit: str = Field(default="each", max_length=20)
    track_inventory: bool = True
    track_serials: bool = False
    attributes: dict[str, Any] | None = None
    modifier_group_id: UUID | None = None
    opening_stock: Decimal = Field(default=Decimal("0"), ge=0, max_digits=12, decimal_places=3)
    reorder_point: int = Field(default=10, ge=0, le=2_000_000_000)

    @field_validator("unit", mode="after")
    @classmethod
    def validate_unit(cls, value: str) -> str:
        if value not in PRODUCT_UNITS:
            raise ValueError(f"unit must be one of {sorted(PRODUCT_UNITS)}")
        return value


class ProductUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=180)
    sku: str | None = Field(default=None, min_length=1, max_length=80)
    price: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    cost_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    tax_rate: Decimal | None = Field(default=None, ge=0, le=100, max_digits=5, decimal_places=2)
    category_id: UUID | None = None
    description: str | None = Field(default=None, max_length=4000)
    image: str | None = Field(default=None, max_length=500)
    barcode: str | None = Field(default=None, max_length=80)
    brand: str | None = Field(default=None, max_length=120)
    unit: str | None = Field(default=None, max_length=20)
    track_inventory: bool | None = None
    track_serials: bool | None = None
    attributes: dict[str, Any] | None = None
    modifier_group_id: UUID | None = None
    is_active: bool | None = None

    @field_validator("unit", mode="after")
    @classmethod
    def validate_unit(cls, value: str | None) -> str | None:
        if value is not None and value not in PRODUCT_UNITS:
            raise ValueError(f"unit must be one of {sorted(PRODUCT_UNITS)}")
        return value


class ProductOptionValueRead(APIModel):
    id: UUID
    value: str
    position: int = 0


class ProductOptionRead(APIModel):
    id: UUID
    name: str
    position: int = 0
    values: list[ProductOptionValueRead] = Field(default_factory=list)


class ProductVariantRead(APIModel):
    id: UUID
    product_id: UUID
    sku: str
    barcode: str | None = None
    name: str
    image: str | None = None
    price: Decimal | None = None
    cost_price: Decimal | None = None
    # Selling price from the next in-stock received lot, when that lot carries a
    # purchase-order override. Null means the catalog price applies.
    selling_price: Decimal | None = None
    # For serial-tracked stock: lowest and highest effective selling price across
    # in-stock serial units (a unit's PO override, or the catalog price). Lets the
    # POS show "from $X" without listing one product card per price.
    serial_price_min: Decimal | None = None
    serial_price_max: Decimal | None = None
    attributes: dict[str, Any] | None = None
    is_active: bool = True
    position: int = 0
    on_hand: float = 0
    reorder_point: int = 10


class ProductVariantInput(BaseModel):
    id: UUID | None = None
    sku: str = Field(min_length=1, max_length=80)
    barcode: str | None = Field(default=None, max_length=80)
    name: str = Field(min_length=1, max_length=180)
    image: str | None = Field(default=None, max_length=500)
    price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    cost_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    attributes: dict[str, Any] | None = None
    is_active: bool = True
    opening_stock: Decimal = Field(default=Decimal("0"), ge=0, max_digits=12, decimal_places=3)
    reorder_point: int = Field(default=10, ge=0, le=2_000_000_000)


class ProductVariantsSetRequest(BaseModel):
    variants: list[ProductVariantInput] = Field(default_factory=list)


class MediaAssetRead(APIModel):
    id: UUID
    url: str
    sha256: str
    content_type: str | None = None
    byte_size: int = 0
    original_filename: str | None = None
    created_at: datetime


class SerialPhotoRead(APIModel):
    id: UUID
    serial_id: UUID
    url: str
    position: int = 0
    created_at: datetime


class ProductSerialRead(APIModel):
    id: UUID
    product_id: UUID
    variant_id: UUID | None = None
    store_id: UUID | None = None
    serial_number: str
    imei: str | None = None
    status: str = "in_stock"
    cost_price: Decimal | None = None
    selling_price: Decimal | None = None
    supplier_warranty_months: int | None = None
    supplier_warranty_until: datetime | None = None
    customer_warranty_months: int | None = None
    customer_warranty_until: datetime | None = None
    sold_at: datetime | None = None
    refurb_cost: Decimal | None = None
    scrapped_at: datetime | None = None
    write_off_cost: Decimal | None = None
    condition_grade: str | None = None
    battery_health: int | None = None
    battery_cycle_count: int | None = None
    condition_report: dict[str, Any] | None = None
    supplier_id: UUID | None = None
    supplier_name: str | None = None
    purchase_order_id: UUID | None = None
    graded_at: datetime | None = None
    graded_by: UUID | None = None
    photos: list[SerialPhotoRead] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class SerialRepairOrderRead(APIModel):
    """A repair job linked to a serial, shown in the serial's service history."""

    id: UUID
    job_number: str
    store_id: UUID
    device_description: str
    issue: str
    status: str
    shop_owned: bool = False
    quote_total: Decimal | None = None
    order_id: UUID | None = None
    warranty_claim_id: UUID | None = None
    received_at: datetime
    completed_at: datetime | None = None
    collected_at: datetime | None = None


class SerialWarrantyClaimRead(APIModel):
    """A warranty claim linked to a serial, shown in the serial's service history."""

    id: UUID
    claim_number: str
    status: str
    resolution: str | None = None
    issue: str
    cost: Decimal | None = None
    replacement_serial_id: UUID | None = None
    claimed_at: datetime
    decided_at: datetime | None = None
    resolved_at: datetime | None = None


class ProductSerialInput(BaseModel):
    serial_number: str = Field(min_length=1, max_length=120)
    imei: str | None = Field(default=None, max_length=40)
    variant_id: UUID | None = None
    cost_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    selling_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    supplier_warranty_months: int | None = Field(default=None, ge=0, le=1200)
    customer_warranty_months: int | None = Field(default=None, ge=0, le=1200)
    condition_grade: str | None = Field(default=None, max_length=20)
    battery_health: int | None = Field(default=None, ge=0, le=100)
    battery_cycle_count: int | None = Field(default=None, ge=0, le=1_000_000)
    condition_report: dict[str, Any] | None = None
    supplier_id: UUID | None = None

    @field_validator("condition_grade")
    @classmethod
    def _validate_condition_grade(cls, value: str | None) -> str | None:
        return normalize_condition_grade(value)


class ProductSerialsSetRequest(BaseModel):
    serials: list[ProductSerialInput] = Field(default_factory=list)


class ProductSerialUpdateRequest(BaseModel):
    # Correcting a mistyped number is allowed only while the unit is unsold.
    serial_number: str | None = Field(default=None, min_length=1, max_length=120)
    status: Literal["in_stock", "sold", "returned", "defective", "scrapped"] | None = None
    imei: str | None = Field(default=None, max_length=40)
    cost_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    selling_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    supplier_warranty_months: int | None = Field(default=None, ge=0, le=1200)
    customer_warranty_months: int | None = Field(default=None, ge=0, le=1200)
    variant_id: UUID | None = None
    condition_grade: str | None = Field(default=None, max_length=20)
    battery_health: int | None = Field(default=None, ge=0, le=100)
    battery_cycle_count: int | None = Field(default=None, ge=0, le=1_000_000)
    condition_report: dict[str, Any] | None = None
    supplier_id: UUID | None = None

    @field_validator("condition_grade")
    @classmethod
    def _validate_condition_grade(cls, value: str | None) -> str | None:
        return normalize_condition_grade(value)


class SerialLookupRead(APIModel):
    id: UUID
    serial_number: str
    imei: str | None = None
    status: str
    product_id: UUID
    product_name: str
    variant_id: UUID | None = None
    variant_name: str | None = None
    store_id: UUID | None = None
    cost_price: Decimal | None = None
    selling_price: Decimal | None = None
    supplier_warranty_months: int | None = None
    supplier_warranty_until: datetime | None = None
    customer_warranty_months: int | None = None
    customer_warranty_until: datetime | None = None
    sold_at: datetime | None = None
    condition_grade: str | None = None
    battery_health: int | None = None
    battery_cycle_count: int | None = None
    supplier_id: UUID | None = None
    supplier_name: str | None = None
    order_number: str | None = None
    customer_name: str | None = None
    customer_id: UUID | None = None
    photos: list[SerialPhotoRead] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class POSProductHit(APIModel):
    """A sellable catalogue line returned by the till search.

    ``variant_id`` is null for simple products; otherwise one hit is emitted per
    active variant, mirroring how the POS flattens products into cart lines.
    """

    product_id: UUID
    variant_id: UUID | None = None
    name: str
    variant_name: str | None = None
    sku: str
    barcode: str | None = None
    price: Decimal
    stock: float = 0
    image: str | None = None
    track_serials: bool = False
    serial_price_min: Decimal | None = None
    serial_price_max: Decimal | None = None


class POSSerialHit(APIModel):
    """An in-stock serial unit a cashier can add to the cart.

    Deliberately excludes cost, supplier and warranty fields: those belong to
    the manager-facing serial lookup, not the till. Cosmetic condition is safe
    to show so the cashier can pick the right unit.
    """

    id: UUID
    serial_number: str
    imei: str | None = None
    product_id: UUID
    variant_id: UUID | None = None
    product_name: str
    variant_name: str | None = None
    sku: str
    price: Decimal
    image: str | None = None
    condition_grade: str | None = None
    battery_health: int | None = None
    battery_cycle_count: int | None = None


class POSSearchResult(APIModel):
    """Grouped results for the single POS search/scan field."""

    products: list[POSProductHit] = Field(default_factory=list)
    serials: list[POSSerialHit] = Field(default_factory=list)


class SerialConditionRequest(BaseModel):
    """Record a condition assessment for a unit (initial grade or a re-grade)."""

    condition_grade: str | None = Field(default=None, max_length=20)
    battery_health: int | None = Field(default=None, ge=0, le=100)
    battery_cycle_count: int | None = Field(default=None, ge=0, le=1_000_000)
    condition_report: dict[str, Any] | None = None

    @field_validator("condition_grade")
    @classmethod
    def _validate_condition_grade(cls, value: str | None) -> str | None:
        return normalize_condition_grade(value)


class SerialConditionHistoryRead(APIModel):
    id: UUID
    serial_id: UUID
    condition_grade: str | None = None
    battery_health: int | None = None
    battery_cycle_count: int | None = None
    condition_report: dict[str, Any] | None = None
    graded_by: UUID | None = None
    graded_at: datetime
    created_at: datetime


class SerialServiceTicketRead(APIModel):
    id: UUID
    serial_id: UUID
    store_id: UUID | None = None
    ticket_type: str
    status: str
    summary: str
    description: str | None = None
    cost: Decimal | None = None
    resolved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class SerialDetailRead(ProductSerialRead):
    """One serial with its linked repair, warranty and service history."""

    repair_orders: list[SerialRepairOrderRead] = Field(default_factory=list)
    warranty_claims: list[SerialWarrantyClaimRead] = Field(default_factory=list)
    service_tickets: list[SerialServiceTicketRead] = Field(default_factory=list)


class SerialServiceTicketCreateRequest(BaseModel):
    ticket_type: Literal["repair", "warranty", "inspection"] = "repair"
    summary: str = Field(min_length=1, max_length=180)
    description: str | None = Field(default=None, max_length=4000)
    cost: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)


class SerialServiceTicketUpdateRequest(BaseModel):
    status: Literal["open", "in_progress", "resolved", "cancelled"] | None = None
    summary: str | None = Field(default=None, min_length=1, max_length=180)
    description: str | None = Field(default=None, max_length=4000)
    cost: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)


class MarginLineRow(APIModel):
    """One paid sale line behind a product's grouped margin."""

    order_id: UUID
    order_number: str
    paid_at: datetime | None = None
    variant_name: str | None = None
    sku: str
    quantity: float
    revenue: Decimal
    cost: Decimal
    margin: Decimal
    margin_percent: float
    # Where the frozen basis came from: serial, weighted_average, batch,
    # variant, product, or null when no basis could be determined.
    cost_source: str | None = None


class MarginReportRow(APIModel):
    product_id: UUID
    product_name: str
    sku: str
    quantity: float
    revenue: Decimal
    cost: Decimal
    margin: Decimal
    margin_percent: float
    # Every sale that contributed to the row, so a product sold twice at
    # different costs is not hidden behind one average.
    lines: list["MarginLineRow"] = Field(default_factory=list)


class ComboMarginRow(APIModel):
    combo_id: UUID | None = None
    combo_name: str
    quantity: float
    revenue: Decimal
    cost: Decimal
    margin: Decimal
    margin_percent: float


class VariantMarginRow(APIModel):
    product_id: UUID
    product_name: str
    variant_id: UUID
    variant_name: str
    sku: str
    quantity: float
    revenue: Decimal
    cost: Decimal
    margin: Decimal
    margin_percent: float


class CategoryMarginRow(APIModel):
    category_id: UUID | None = None
    category_name: str
    quantity: float
    revenue: Decimal
    cost: Decimal
    margin: Decimal
    margin_percent: float


class MarginReport(APIModel):
    from_date: date
    to_date: date
    currency_code: str
    revenue: Decimal
    cost: Decimal
    margin: Decimal
    margin_percent: float
    rows: list[MarginReportRow] = Field(default_factory=list)
    combos: list[ComboMarginRow] = Field(default_factory=list)
    by_variant: list[VariantMarginRow] = Field(default_factory=list)
    by_category: list[CategoryMarginRow] = Field(default_factory=list)


class CustomReportRow(APIModel):
    key: str
    label: str
    quantity: float = 0.0
    revenue: Decimal = Decimal("0.00")
    cost: Decimal = Decimal("0.00")
    margin: Decimal = Decimal("0.00")
    margin_percent: float = 0.0
    transactions: int = 0
    items_sold: float = 0.0
    avg_unit_price: Decimal = Decimal("0.00")


class CustomReportResponse(APIModel):
    from_date: date
    to_date: date
    currency_code: str
    metrics: list[str] = Field(default_factory=list)
    group_by: list[str] = Field(default_factory=list)
    sort_by: str | None = None
    sort_dir: str = "desc"
    top_n: int | None = None
    filters: dict[str, list[str] | str | None] = Field(default_factory=dict)
    rows: list[CustomReportRow] = Field(default_factory=list)
    totals: dict[str, Decimal] = Field(default_factory=dict)
    previous_from_date: date | None = None
    previous_to_date: date | None = None
    previous_rows: list[CustomReportRow] = Field(default_factory=list)
    previous_totals: dict[str, Decimal] = Field(default_factory=dict)
    # Choices that exist in this store, so the builder can offer dropdowns
    # instead of asking the owner to type internal values such as "dine_in".
    filter_options: dict[str, list[dict[str, str]]] = Field(default_factory=dict)


class CustomReportAIRequest(APIModel):
    query: str


class CustomReportAIResponse(APIModel):
    metrics: list[str]
    group_by: list[str]
    filters: dict[str, str] = Field(default_factory=dict)
    sort_by: str | None = None
    sort_dir: str = "desc"
    top_n: int | None = None
    from_date: date | None = None
    to_date: date | None = None
    explanation: str = ""


class CustomReportInsightsRequest(APIModel):
    metrics: list[str] = Field(default_factory=list)
    group_by: list[str] = Field(default_factory=list)
    rows: list[dict] = Field(default_factory=list)
    totals: dict[str, float | str] = Field(default_factory=dict)
    previous_rows: list[dict] | None = None
    previous_totals: dict[str, float | str] | None = None
    from_date: date | None = None
    to_date: date | None = None


class CustomReportInsightsResponse(APIModel):
    insights: str = ""


class ConditionGradeMarginRow(APIModel):
    condition_grade: str | None = None
    quantity: float = 0
    revenue: Decimal = Decimal("0.00")
    cost: Decimal = Decimal("0.00")
    margin: Decimal = Decimal("0.00")
    margin_percent: float = 0.0


class ConditionOnHandRow(APIModel):
    condition_grade: str | None = None
    units: int = 0
    avg_battery_health: float | None = None


class ConditionBatteryBucket(APIModel):
    label: str
    count: int


class ConditionSupplierRow(APIModel):
    supplier_id: UUID | None = None
    supplier_name: str | None = None
    units: int = 0
    in_stock: int = 0
    sold: int = 0
    returned: int = 0
    defective: int = 0


class ConditionReport(APIModel):
    from_date: date
    to_date: date
    currency_code: str
    # Graded (assessed) sales only. Unassessed lines are reported separately so
    # a stock item that still needs grading is never counted as graded revenue.
    revenue: Decimal
    cost: Decimal
    margin: Decimal
    margin_percent: float
    unassessed_revenue: Decimal = Decimal("0.00")
    unassessed_cost: Decimal = Decimal("0.00")
    unassessed_margin: Decimal = Decimal("0.00")
    unassessed_quantity: float = 0
    needs_grading_count: int = 0
    by_grade: list[ConditionGradeMarginRow] = Field(default_factory=list)
    on_hand_by_grade: list[ConditionOnHandRow] = Field(default_factory=list)
    battery: list[ConditionBatteryBucket] = Field(default_factory=list)
    suppliers: list[ConditionSupplierRow] = Field(default_factory=list)


class AttributeSuggestions(APIModel):
    keys: list[str] = Field(default_factory=list)
    values: dict[str, list[str]] = Field(default_factory=dict)
    brands: list[str] = Field(default_factory=list)
    names: list[str] = Field(default_factory=list)
    skus: list[str] = Field(default_factory=list)
    variant_names: list[str] = Field(default_factory=list)
    variant_skus: list[str] = Field(default_factory=list)


class ModifierRead(APIModel):
    id: UUID
    name: str
    price_delta: Decimal
    ingredient_product_id: UUID | None = None
    quantity: int = 1
    is_default: bool = False
    position: int = 0


class ModifierGroupRead(APIModel):
    id: UUID
    name: str
    min_select: int = 0
    max_select: int = 1
    is_required: bool = False
    position: int = 0
    modifiers: list[ModifierRead] = Field(default_factory=list)


class ModifierInput(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    price_delta: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)
    ingredient_product_id: UUID | None = None
    quantity: int = Field(default=1, ge=1, le=1_000_000)
    is_default: bool = False


class ModifierGroupInput(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    min_select: int = Field(default=0, ge=0, le=100)
    max_select: int = Field(default=1, ge=0, le=100)
    is_required: bool = False
    modifiers: list[ModifierInput] = Field(default_factory=list)


class ComboItemInput(BaseModel):
    product_id: UUID
    variant_id: UUID | None = None
    quantity: Decimal = Field(default=Decimal("1"), gt=0, max_digits=12, decimal_places=3)


class ComboItemRead(APIModel):
    id: UUID
    product_id: UUID
    variant_id: UUID | None = None
    product_name: str
    variant_name: str | None = None
    sku: str
    quantity: float = 1
    unit_price: Decimal
    position: int = 0


class ComboGroupOptionInput(BaseModel):
    product_id: UUID
    variant_id: UUID | None = None
    price_delta: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)


class ComboGroupOptionRead(APIModel):
    id: UUID
    product_id: UUID
    variant_id: UUID | None = None
    product_name: str
    variant_name: str | None = None
    sku: str
    price_delta: Decimal
    position: int = 0


class ComboGroupInput(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    min_select: int = Field(default=1, ge=0, le=100)
    max_select: int = Field(default=1, ge=1, le=100)
    is_required: bool = True
    options: list[ComboGroupOptionInput] = Field(min_length=1, max_length=100)


class ComboGroupRead(APIModel):
    id: UUID
    name: str
    min_select: int = 1
    max_select: int = 1
    is_required: bool = True
    position: int = 0
    options: list[ComboGroupOptionRead] = Field(default_factory=list)


class ComboSelectionInput(BaseModel):
    group_id: UUID
    option_id: UUID
    quantity: Decimal = Field(default=Decimal("1"), gt=0, max_digits=12, decimal_places=3)


class ComboInput(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    sku: str | None = Field(default=None, max_length=80)
    description: str | None = Field(default=None, max_length=2000)
    image: str | None = Field(default=None, max_length=500)
    price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    is_active: bool = True
    items: list[ComboItemInput] = Field(default_factory=list, max_length=100)
    groups: list[ComboGroupInput] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def require_a_component(self) -> "ComboInput":
        # A combo is either fixed items, choice groups, or a mix.
        if not self.items and not self.groups:
            raise ValueError("A combo needs at least one item or group")
        return self


class ComboRead(APIModel):
    id: UUID
    company_id: UUID
    name: str
    sku: str | None = None
    description: str | None = None
    image: str | None = None
    price: Decimal
    is_active: bool
    position: int = 0
    created_at: datetime
    updated_at: datetime
    items: list[ComboItemRead] = Field(default_factory=list)
    groups: list[ComboGroupRead] = Field(default_factory=list)


class TradeInCreateRequest(BaseModel):
    product_id: UUID
    variant_id: UUID | None = None
    customer_id: UUID | None = None
    serial_number: str = Field(min_length=1, max_length=120)
    imei: str | None = Field(default=None, max_length=40)
    condition_grade: str | None = Field(default=None, max_length=20)
    battery_health: int | None = Field(default=None, ge=0, le=100)
    condition_report: dict[str, Any] | None = None
    assessed_value: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    kind: Literal["trade_in", "buyback"] = "trade_in"
    payout_method: Literal["store_credit", "cash", "khqr", "bank_transfer"] | None = None
    notes: str | None = Field(default=None, max_length=1000)


class TradeInRead(APIModel):
    id: UUID
    store_id: UUID
    customer_id: UUID | None = None
    product_id: UUID
    product_name: str
    serial_id: UUID | None = None
    order_id: UUID | None = None
    serial_number: str
    imei: str | None = None
    condition_grade: str | None = None
    battery_health: int | None = None
    assessed_value: Decimal
    kind: str
    payout_method: str | None = None
    status: str
    notes: str | None = None
    created_at: datetime


class WarrantyClaimCreateRequest(BaseModel):
    serial_id: UUID
    issue: str = Field(min_length=1, max_length=180)
    description: str | None = Field(default=None, max_length=2000)
    customer_id: UUID | None = None
    # When the customer actually reported the fault. Omit for "now". A date with
    # no timezone is read as the store's local day, so a late filing lands in the
    # period it belongs to instead of the day it was typed in.
    claimed_at: datetime | None = None


class WarrantyClaimDecideRequest(BaseModel):
    approve: bool
    resolution: Literal["repair", "replace", "refund", "deny"] | None = None
    note: str | None = Field(default=None, max_length=1000)


class WarrantyClaimResolveRequest(BaseModel):
    resolution: Literal["repair", "replace", "refund", "deny"]
    note: str | None = Field(default=None, max_length=1000)
    cost: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    # A replacement is an existing unit of the same product and variant, taken
    # out of stock. It is never a new serial number typed by hand: that minted a
    # second unit whose stock and purchase provenance did not exist.
    replacement_serial_id: UUID | None = None
    # How the replacement's warranty is derived, and the term a ``reset`` uses.
    warranty_policy: Literal["carry_over", "reset"] | None = None
    warranty_months: int | None = Field(default=None, ge=0, le=1200)
    # The day the customer actually collected the replacement. Defaults to now;
    # it can be set back to when the swap really happened.
    exchanged_at: datetime | None = None
    # What the returned unit becomes. A faulty unit must never go back on the
    # shelf, so the default is the non-sellable bucket.
    returned_unit_status: Literal["defective", "returned"] = "defective"
    refund_id: UUID | None = None


class WarrantyClaimSupplierCreditRequest(BaseModel):
    """What the supplier reimbursed for a resolved claim, and when."""

    amount: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    # Omit for "now". A credit recorded a few days after the supplier sent it
    # keeps its own date, so it reports in the right period.
    received_at: datetime | None = None
    note: str | None = Field(default=None, max_length=1000)


class RepairOrderCreateRequest(BaseModel):
    customer_id: UUID | None = None
    serial_id: UUID | None = None
    serial_number: str | None = Field(default=None, max_length=120)
    imei: str | None = Field(default=None, max_length=40)
    device_description: str = Field(min_length=1, max_length=180)
    accessories: list[str] = Field(default_factory=list, max_length=50)
    issue: str = Field(min_length=1, max_length=2000)
    technician_id: UUID | None = None
    promised_at: datetime | None = None


class RepairOrderUpdateRequest(BaseModel):
    device_description: str | None = Field(default=None, min_length=1, max_length=180)
    accessories: list[str] | None = Field(default=None, max_length=50)
    issue: str | None = Field(default=None, min_length=1, max_length=2000)
    diagnosis: str | None = Field(default=None, max_length=4000)
    technician_id: UUID | None = None
    promised_at: datetime | None = None


class RepairOrderActionRequest(BaseModel):
    note: str | None = Field(default=None, max_length=1000)


class RepairOrderCollectRequest(BaseModel):
    """How a finished repair is invoiced and paid at the counter."""

    # The non-inventory product that bills labour/fee lines. Remembered on the
    # store after the first collection.
    labour_product_id: UUID | None = None
    payment_method: Literal["cash", "card", "bank", "khqr"] = "cash"
    note: str | None = Field(default=None, max_length=1000)


class RepairOrderWarrantyRequest(BaseModel):
    """Close an open repair as warranty work by linking the customer's claim."""

    claim_id: UUID
    note: str | None = Field(default=None, max_length=1000)


class RepairOrderLineCreateRequest(BaseModel):
    kind: Literal["labour", "part", "fee"] = "labour"
    description: str = Field(min_length=1, max_length=180)
    quantity: Decimal = Field(default=Decimal("1"), gt=0, max_digits=12, decimal_places=3)
    unit_price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    # A part line must name a product so it can be drawn from stock later.
    product_id: UUID | None = None
    variant_id: UUID | None = None
    # A serialised part product needs the exact in-stock unit; one per line.
    serial_number: str | None = Field(default=None, max_length=120)


class RepairOrderLineRead(APIModel):
    id: UUID
    kind: str
    description: str
    quantity: Decimal
    unit_price: Decimal
    line_total: Decimal
    product_id: UUID | None = None
    variant_id: UUID | None = None
    serial_number: str | None = None
    unit_cost: Decimal | None = None
    stock_consumed: bool = False


class RepairOrderEventRead(APIModel):
    id: UUID
    from_status: str | None = None
    to_status: str
    note: str | None = None
    actor_id: UUID | None = None
    created_at: datetime


class RepairOrderRead(APIModel):
    id: UUID
    store_id: UUID
    job_number: str
    customer_id: UUID | None = None
    customer_name: str | None = None
    serial_id: UUID | None = None
    serial_number: str | None = None
    imei: str | None = None
    device_description: str
    accessories: list[str] = Field(default_factory=list)
    issue: str
    diagnosis: str | None = None
    status: str
    shop_owned: bool = False
    technician_id: UUID | None = None
    quote_total: Decimal | None = None
    approved_at: datetime | None = None
    promised_at: datetime | None = None
    order_id: UUID | None = None
    warranty_claim_id: UUID | None = None
    service_ticket_id: UUID | None = None
    received_at: datetime
    completed_at: datetime | None = None
    collected_at: datetime | None = None
    created_at: datetime
    lines: list[RepairOrderLineRead] = Field(default_factory=list)
    events: list[RepairOrderEventRead] = Field(default_factory=list)


class WarrantyClaimEventRead(APIModel):
    id: UUID
    from_status: str | None = None
    to_status: str
    note: str | None = None
    actor_id: UUID | None = None
    created_at: datetime


class WarrantyClaimRead(APIModel):
    id: UUID
    store_id: UUID
    claim_number: str
    serial_id: UUID
    serial_number: str | None = None
    # The claimed unit's product/variant, so the client can offer only units of
    # the same product as a replacement.
    product_id: UUID | None = None
    variant_id: UUID | None = None
    product_name: str | None = None
    variant_name: str | None = None
    customer_id: UUID | None = None
    order_id: UUID | None = None
    status: str
    resolution: str | None = None
    issue: str
    description: str | None = None
    cost: Decimal | None = None
    replacement_serial_id: UUID | None = None
    replacement_serial_number: str | None = None
    exchanged_at: datetime | None = None
    warranty_policy: str | None = None
    warranty_until: datetime | None = None
    supplier_credit: Decimal | None = None
    supplier_credit_at: datetime | None = None
    refund_id: UUID | None = None
    service_ticket_id: UUID | None = None
    claimed_at: datetime
    decided_at: datetime | None = None
    resolved_at: datetime | None = None
    events: list[WarrantyClaimEventRead] = Field(default_factory=list)


class ProductBatchRead(APIModel):
    id: UUID
    product_id: UUID
    variant_id: UUID | None = None
    store_id: UUID | None = None
    batch_code: str | None = None
    expiry_date: date | None = None
    quantity_on_hand: float = 0
    cost_price: Decimal | None = None
    selling_price: Decimal | None = None
    created_at: datetime
    updated_at: datetime


class ExpiringBatchRead(APIModel):
    id: UUID
    product_id: UUID
    product_name: str
    variant_id: UUID | None = None
    variant_name: str | None = None
    batch_code: str | None = None
    expiry_date: date | None = None
    quantity_on_hand: float = 0
    days_until_expiry: int | None = None


class ProductBatchInput(BaseModel):
    batch_code: str | None = Field(default=None, max_length=80)
    variant_id: UUID | None = None
    expiry_date: date | None = None
    quantity_on_hand: Decimal = Field(default=Decimal("0"), ge=0, max_digits=12, decimal_places=3)
    cost_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    selling_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)


class ProductBatchesSetRequest(BaseModel):
    batches: list[ProductBatchInput] = Field(default_factory=list)


class ProductRead(APIModel):
    id: UUID
    company_id: UUID
    category_id: UUID | None
    name: str
    sku: str
    description: str | None
    image: str | None = None
    barcode: str | None = None
    brand: str | None = None
    unit: str = "each"
    track_inventory: bool = True
    track_serials: bool = False
    is_sample: bool = False
    attributes: dict[str, Any] | None = None
    modifier_group_id: UUID | None = None
    price: Decimal
    cost_price: Decimal | None
    selling_price: Decimal | None = None
    # For serial-tracked stock: lowest and highest effective selling price across
    # in-stock serial units (a unit's PO override, or the catalog price).
    serial_price_min: Decimal | None = None
    serial_price_max: Decimal | None = None
    tax_rate: Decimal | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime
    category: CategoryRead | None = None
    on_hand: float = 0
    reorder_point: int = 10
    variants: list[ProductVariantRead] = Field(default_factory=list)


class InventoryVariantRead(APIModel):
    variant_id: UUID
    name: str
    sku: str
    on_hand: float
    reorder_point: int
    status: Literal["healthy", "low", "out"]
    # Per-unit cost basis and exact total cost of the units on hand. The unit
    # cost uses received serial/PO/batch costs before the catalog fallback;
    # ``stock_cost`` is null when any unit on hand has no known cost.
    price: Decimal | None = None
    cost_price: Decimal | None = None
    stock_cost: Decimal | None = None
    selling_price: Decimal | None = None


class InventoryRead(APIModel):
    store_id: UUID
    product_id: UUID
    product_name: str
    sku: str
    price: Decimal
    selling_price: Decimal | None = None
    # Per-unit cost basis for the stock on hand, with the catalog cost as the
    # final fallback for stock received before cost layers existed. Null when
    # the value is unknown; the UI must not treat a missing cost as zero.
    cost_price: Decimal | None = None
    # Exact total cost of the units on hand. Null when any unit on hand has no
    # cost basis.
    stock_cost: Decimal | None = None
    on_hand: float
    reorder_point: int
    status: Literal["healthy", "low", "out"]
    updated_at: datetime
    track_serials: bool = False
    image: str | None = None
    variants: list[InventoryVariantRead] = Field(default_factory=list)


APPROVAL_ACTIONS: tuple[str, ...] = ("refund", "discount", "cancel_paid_order", "price_cost_edit", "stock_write_off", "loyalty_adjust", "expense", "repair_quote")

# Settings and permissions stay owner-only and are intentionally not configurable.
APPROVAL_OWNER_ONLY = ("settings_permissions",)


class ApprovalRule(BaseModel):
    mode: Literal["off", "review", "approval"] = "off"
    threshold: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    approvers: list[Literal["owner", "manager", "inventory_manager"]] = Field(default_factory=lambda: ["owner", "manager"])


def default_approval_policy() -> dict:
    return {
        "enabled": False,
        "maker_checker": True,
        "expiry_minutes": 60,
        "notify_in_app": True,
        "notify_telegram": False,
        "rules": {
            "refund": {"mode": "review", "threshold": "50", "approvers": ["owner", "manager"]},
            "discount": {"mode": "review", "threshold": "10", "approvers": ["owner", "manager"]},
            "cancel_paid_order": {"mode": "review", "threshold": None, "approvers": ["owner", "manager"]},
            "price_cost_edit": {"mode": "review", "threshold": None, "approvers": ["owner"]},
            "stock_write_off": {"mode": "review", "threshold": "10", "approvers": ["owner", "manager"]},
            "loyalty_adjust": {"mode": "review", "threshold": "100", "approvers": ["owner", "manager"]},
            "expense": {"mode": "review", "threshold": "100", "approvers": ["owner", "manager"]},
            "repair_quote": {"mode": "review", "threshold": "100", "approvers": ["owner", "manager"]},
        },
    }


class ApprovalPolicy(BaseModel):
    enabled: bool = False
    maker_checker: bool = True
    expiry_minutes: int = Field(default=60, ge=5, le=1440)
    notify_in_app: bool = True
    notify_telegram: bool = False
    rules: dict[str, ApprovalRule] = Field(default_factory=dict)


class ApprovalPolicyRead(BaseModel):
    policy: ApprovalPolicy
    available: bool = False
    team_size: int = 0
    has_manager: bool = False
    has_inventory_manager: bool = False
    has_cashier: bool = False


class ApprovalDecisionRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=255)


class ApprovalRequestRead(APIModel):
    id: UUID
    action: str
    status: str
    amount: Decimal | None = None
    reason: str | None = None
    store_id: UUID | None = None
    requested_by: UUID | None = None
    decided_by: UUID | None = None
    decided_at: datetime | None = None
    decision_reason: str | None = None
    created_at: datetime
    expires_at: datetime | None = None
    payload: dict[str, Any] | None = None


class StockMovementRead(APIModel):
    """One auditable change to on-hand stock, with why it happened."""

    id: UUID
    created_at: datetime
    product_id: UUID
    product_name: str
    variant_id: UUID | None = None
    variant_name: str | None = None
    quantity: Decimal
    movement_type: str
    reason: str | None = None
    reference_id: str | None = None
    unit_cost: Decimal | None = None
    actor: str | None = None


class InventoryAdjustRequest(BaseModel):
    quantity: Decimal = Field(ge=0, max_digits=12, decimal_places=3)
    reason: str = Field(default="manual_adjustment", min_length=1, max_length=255)
    variant_id: UUID | None = None


class InventoryRestockSerialInput(BaseModel):
    """One received unit, with its own cost, source and condition.

    When a restock sends ``serials``, each entry overrides the batch-level
    defaults on the parent request for that unit.
    """

    serial_number: str = Field(min_length=1, max_length=120)
    imei: str | None = Field(default=None, max_length=40)
    unit_cost: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    selling_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    supplier_id: UUID | None = None
    supplier_warranty_months: int | None = Field(default=None, ge=0, le=1200)
    customer_warranty_months: int | None = Field(default=None, ge=0, le=1200)
    condition_grade: str | None = Field(default=None, max_length=20)
    battery_health: int | None = Field(default=None, ge=0, le=100)
    battery_cycle_count: int | None = Field(default=None, ge=0, le=1_000_000)
    condition_report: dict[str, Any] | None = None

    @field_validator("condition_grade")
    @classmethod
    def _validate_condition_grade(cls, value: str | None) -> str | None:
        return normalize_condition_grade(value)


class InventoryRestockRequest(BaseModel):
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)
    supplier: str | None = Field(default=None, max_length=120)
    reference: str | None = Field(default=None, max_length=120)
    reason: str | None = Field(default=None, max_length=255)
    variant_id: UUID | None = None
    serial_numbers: list[str] | None = Field(default=None, max_length=500)
    serials: list[InventoryRestockSerialInput] | None = Field(default=None, max_length=500)
    unit_cost: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    supplier_warranty_months: int | None = Field(default=None, ge=0, le=1200)
    customer_warranty_months: int | None = Field(default=None, ge=0, le=1200)


class PurchaseOrderReceiveItem(BaseModel):
    """How many units of one ordered line arrived, and their serials if needed.

    A serial-tracked line must carry one entry per unit: the serial is the unit,
    so it can only be captured when the stock is physically received. Each entry
    reuses the stock-receipt shape, so per-unit cost, supplier and the condition
    of a used device travel with the unit.
    """

    product_id: UUID
    variant_id: UUID | None = None
    quantity: int = Field(gt=0, le=100_000)
    serials: list[InventoryRestockSerialInput] | None = Field(default=None, max_length=500)


class PurchaseOrderReceiveRequest(BaseModel):
    """A partial or complete receipt of a purchase order.

    An empty body receives everything still outstanding, which is what a client
    that never sent a body (the Android till, older web bundles) gets. Lines with
    serial-tracked products still have to be received with their serials, so
    those clients are told what to send instead of being rejected outright.
    """

    items: list[PurchaseOrderReceiveItem] = Field(default_factory=list, max_length=200)


class PurchaseOrderUpdateItem(BaseModel):
    """One edited line on an open purchase order."""

    product_id: UUID
    variant_id: UUID | None = None
    quantity: int = Field(gt=0, le=100_000)
    unit_cost: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    selling_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)


class PurchaseOrderUpdateRequest(BaseModel):
    """Replace the editable fields of an open purchase order.

    Only orders that are ``ordered`` or ``partially_received`` can be edited.
    A line with received units keeps its identity and cannot drop below what has
    already arrived; its cost is restated through the received-line correction
    instead so stock movements and sold units stay consistent.
    """

    supplier_id: UUID | None = None
    note: str | None = Field(default=None, max_length=255)
    items: list[PurchaseOrderUpdateItem] = Field(min_length=1, max_length=200)


class PurchaseOrderLineCostRequest(BaseModel):
    """Restate the unit cost recorded for one received purchase-order line.

    The cost frozen at receipt is the basis the margin report puts on a sale, so
    a mistyped figure has to be correctable. The line is identified by its
    product and variant, exactly as the order snapshot stores it.
    """

    product_id: UUID
    variant_id: UUID | None = None
    unit_cost: Decimal = Field(ge=0, max_digits=12, decimal_places=2)


class StockTransferItemRequest(BaseModel):
    product_id: UUID
    variant_id: UUID | None = None
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)
    # Required for serial-tracked products: the exact serials to move, one per unit.
    serial_numbers: list[str] | None = Field(default=None, max_length=500)


class StockTransferCreateRequest(BaseModel):
    to_store_id: UUID
    items: list[StockTransferItemRequest] = Field(min_length=1, max_length=200)
    note: str | None = Field(default=None, max_length=255)


class VariantStockTransferRequest(BaseModel):
    """Move stock between two variants of the same product (e.g. fixing a mis-set balance)."""

    from_variant_id: UUID
    to_variant_id: UUID
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)
    reason: str = Field(default="variant_transfer", min_length=1, max_length=255)


class ConsolidatedStoreReportRead(APIModel):
    store_id: UUID
    store_name: str
    transactions: int
    net_sales: Decimal
    gross_sales: Decimal
    items_sold: float
    refunds: Decimal = Decimal("0.00")
    refunds_count: int = 0
    average_order: Decimal = Decimal("0.00")


class ConsolidatedReportRead(APIModel):
    from_date: date
    to_date: date
    stores_count: int
    transactions: int
    items_sold: float
    gross_sales: Decimal
    discounts: Decimal
    tax: Decimal
    net_sales: Decimal
    refunds: Decimal
    refunds_count: int
    net_after_refunds: Decimal
    average_order: Decimal
    base_currency_code: str
    daily_sales: list[dict[str, Any]] = Field(default_factory=list)
    payment_methods: list[dict[str, Any]] = Field(default_factory=list)
    category_sales: list[dict[str, Any]] = Field(default_factory=list)
    top_products: list[dict[str, Any]] = Field(default_factory=list)
    per_store: list[ConsolidatedStoreReportRead] = Field(default_factory=list)
    transactions_detail: list[ReportTransactionRead] = Field(default_factory=list)
    # True when the window has more paid orders than the detail preview carries.
    transactions_detail_truncated: bool = False


class MembershipRead(APIModel):
    id: UUID
    user_id: UUID
    company_id: UUID
    role: str
    status: str
    user: UserRead
    store_ids: list[UUID] = Field(default_factory=list)


class MembershipUpdateRequest(BaseModel):
    role: str | None = None
    store_ids: list[UUID] | None = None
    status: Literal["active", "revoked"] | None = None


class InvitationCreateRequest(BaseModel):
    email: EmailStr
    role: str = "cashier"
    store_ids: list[UUID] = Field(default_factory=list, max_length=20)


class InvitationRead(APIModel):
    id: UUID
    company_id: UUID
    email: EmailStr
    role: str
    store_ids: list[str]
    expires_at: datetime
    accepted_at: datetime | None
    created_at: datetime
    dev_invitation_token: str | None = None


class InvitationAcceptRequest(BaseModel):
    token: str = Field(min_length=20)
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=8, max_length=128)


class CustomerCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    email: EmailStr | None = None
    notes: str | None = Field(default=None, max_length=2000)


class CustomerUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    email: EmailStr | None = None
    notes: str | None = Field(default=None, max_length=2000)
    is_active: bool | None = None


class CustomerBriefRead(APIModel):
    id: UUID
    name: str
    phone: str | None
    email: EmailStr | None


class CustomerRead(APIModel):
    id: UUID
    name: str
    phone: str | None
    email: EmailStr | None
    notes: str | None
    points: Decimal = Decimal("0.00")
    is_active: bool
    created_at: datetime
    # Set once the customer signs in and is matched to a platform shopper, so
    # staff can tell a registered account from an anonymous walk-in.
    shopper_id: UUID | None = None


class CustomerDetailRead(APIModel):
    customer: CustomerRead
    orders_count: int = 0
    total_spent: Decimal = Decimal("0.00")
    # The company's base currency: total_spent is converted into it, so the client
    # must not assume the store's own currency when formatting the figure.
    currency_code: str = "USD"
    orders: list["OrderRead"] = []


class ShiftOpenRequest(BaseModel):
    opening_float: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=12, decimal_places=2)


class ShiftCloseRequest(BaseModel):
    counted_cash: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    notes: str | None = Field(default=None, max_length=255)


class ShiftRead(APIModel):
    id: UUID
    store_id: UUID
    user_id: UUID
    cashier_name: str | None = None
    status: str
    opening_float: Decimal
    opened_at: datetime
    closed_at: datetime | None
    sales_total: Decimal = Decimal("0.00")
    cash_received: Decimal = Decimal("0.00")
    cash_refunds: Decimal = Decimal("0.00")
    cash_expenses: Decimal = Decimal("0.00")
    cash_buybacks: Decimal = Decimal("0.00")
    expected_cash: Decimal = Decimal("0.00")
    counted_cash: Decimal | None = None
    difference: Decimal | None = None
    orders_count: int = 0
    notes: str | None = None


class NotificationRead(APIModel):
    id: UUID
    type: str
    title: str
    body: str | None = None
    # Relative in-workspace destination ("billing?renew=pro&cycle=monthly"), or
    # null when the notification is informational only.
    link: str | None = None
    is_read: bool = False
    created_at: datetime


class ModifierSelectionInput(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    price_delta: Decimal = Field(default=Decimal("0.00"), max_digits=12, decimal_places=2)


class OrderItemRequest(BaseModel):
    product_id: UUID | None = None
    combo_id: UUID | None = None
    combo_selections: list[ComboSelectionInput] = Field(default_factory=list, max_length=100)
    variant_id: UUID | None = None
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)
    # Re-price one line. Used by a repair invoice, which must charge the amount
    # the customer approved rather than the current catalogue price. Guarded by
    # the ``sales.price_override`` permission and never valid on a combo line.
    unit_price: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    serial_numbers: list[str] = Field(default_factory=list, max_length=100)
    modifiers: list[ModifierSelectionInput] = Field(default_factory=list, max_length=50)
    seat: int | None = Field(default=None, ge=1, le=1000)
    course: str | None = Field(default=None, max_length=40)

    @model_validator(mode="after")
    def require_product_or_combo(self) -> "OrderItemRequest":
        # A line sells either a single product/variant or a whole combo bundle.
        if (self.product_id is None) == (self.combo_id is None):
            raise ValueError("Provide either product_id or combo_id, not both")
        return self


class OrderTenderRequest(BaseModel):
    method: Literal["cash", "khqr", "trade_in", "card", "bank"]
    currency_code: str = Field(min_length=3, max_length=3)
    amount: Decimal = Field(gt=0, max_digits=20, decimal_places=8)
    # For method="trade_in": the accepted TradeIn whose credit this tender applies.
    trade_in_id: UUID | None = None

    @field_validator("currency_code", mode="after")
    @classmethod
    def uppercase_currency(cls, value: str) -> str:
        return value.upper()


class OrderCreateRequest(BaseModel):
    items: list[OrderItemRequest] = Field(min_length=1, max_length=100)
    payment_method: Literal["cash", "card", "bank", "khqr"] | None = None
    tenders: list[OrderTenderRequest] | None = Field(default=None, min_length=1, max_length=20)
    change_currency_code: str | None = Field(default=None, min_length=3, max_length=3)
    customer_id: UUID | None = None
    customer_name: str | None = Field(default=None, max_length=160)
    discount: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=12, decimal_places=2)
    # Loyalty points to redeem against this sale; deducted with the order and
    # applied as a discount. Restored on a full refund.
    redeem_points: int = Field(default=0, ge=0, le=1_000_000)
    # Client idempotency key for offline replay: a repeated create with the same
    # id returns the existing order instead of creating a duplicate.
    client_order_id: str | None = Field(default=None, max_length=64)
    tip: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=12, decimal_places=2)
    order_type: Literal["dine_in", "takeaway", "delivery"] = "takeaway"
    table_id: UUID | None = None
    # Reservation / deposit. When ``pickup_at`` is set and the tendered amount is
    # less than the total, the order becomes a reservation: the deposit is taken
    # now, ``hold_stock`` decides whether inventory is drawn off the shelf, and
    # the balance is collected later via ``POST /orders/{id}/collect``.
    pickup_at: datetime | None = None
    pickup_note: str | None = Field(default=None, max_length=500)
    hold_stock: bool = True
    # A sale that happened earlier but is only being keyed now (power cut, offline
    # till). Only a sale paid in full immediately can be backdated; the reason is
    # required and the whole thing is audited. Reports use the sale date, shifts
    # still see the cash in the drawer that took it.
    sale_date: date | None = None
    backdate_reason: str | None = Field(default=None, max_length=255)

    @field_validator("items")
    @classmethod
    def require_unique_products(cls, value: list[OrderItemRequest]) -> list[OrderItemRequest]:
        # A combo is keyed by its own id; a plain line by its product.
        keys = [(item.combo_id or item.product_id, item.variant_id) for item in value]
        if len(keys) != len(set(keys)):
            raise ValueError("Each product variant can appear only once per order")
        return value

    @field_validator("change_currency_code", mode="after")
    @classmethod
    def uppercase_change_currency(cls, value: str | None) -> str | None:
        return value.upper() if value else value


class OrderCollectRequest(BaseModel):
    """Settle the outstanding balance of a ``pending_pickup`` reservation."""

    tenders: list[OrderTenderRequest] = Field(min_length=1, max_length=20)
    change_currency_code: str | None = Field(default=None, min_length=3, max_length=3)

    @field_validator("change_currency_code", mode="after")
    @classmethod
    def uppercase_change_currency(cls, value: str | None) -> str | None:
        return value.upper() if value else value


class OrderPickupUpdateRequest(BaseModel):
    """Update the pickup window of a ``pending_pickup`` reservation."""

    pickup_at: datetime
    pickup_note: str | None = Field(default=None, max_length=500)


class OrderCancelRequest(BaseModel):
    """Cancel a pending order/reservation.

    ``refund_deposit`` overrides the store's ``reservation_cancel_deposit``
    preference for this call: ``True`` refunds the collected deposit, ``False``
    forfeits it, and ``None`` follows the store setting.
    """

    refund_deposit: bool | None = None


class OrderMarkPaidRequest(BaseModel):
    """Record a payment the provider took but Chmaba never saw settle.

    A KHQR payment can leave the customer's account while the webhook is lost
    and the till has already stopped polling, leaving the sale stuck at
    ``payment_pending``. Owners and managers may settle it by hand; the note is
    kept in the audit trail so the override can always be traced back to the
    person and reason behind it.
    """

    note: str | None = Field(default=None, max_length=500)


class PaymentRead(APIModel):
    id: UUID
    order_id: UUID | None = None
    provider: str
    status: str
    amount: Decimal
    currency_code: str
    external_id: str | None
    reference_id: str | None
    qr_string: str | None
    checkout_url: str | None
    created_at: datetime
    approved_at: datetime | None


class OrderItemRead(APIModel):
    id: UUID
    product_id: UUID
    variant_id: UUID | None = None
    variant_name: str | None = None
    attributes: dict[str, Any] | None = None
    modifiers: list[dict[str, Any]] | None = None
    serials: list[str] = Field(default_factory=list)
    condition_grade: str | None = None
    product_name: str
    sku: str
    unit_price: Decimal
    quantity: float
    line_total: Decimal
    combo_id: UUID | None = None
    combo_name: str | None = None
    combo_components: list[dict[str, Any]] | None = None
    seat: int | None = None
    course: str | None = None


DELIVERY_STATUSES = {"none", "pending", "assigned", "out_for_delivery", "delivered", "failed"}


class DeliveryUpdateRequest(BaseModel):
    driver_name: str | None = Field(default=None, max_length=120)
    delivery_address: str | None = Field(default=None, max_length=400)
    delivery_notes: str | None = Field(default=None, max_length=1000)
    status: str | None = None

    @field_validator("status", mode="after")
    @classmethod
    def validate_status(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().lower()
        if cleaned not in DELIVERY_STATUSES:
            raise ValueError("status must be one of: " + ", ".join(sorted(DELIVERY_STATUSES)))
        return cleaned


class OrderRead(APIModel):
    id: UUID
    store_id: UUID
    order_number: str
    status: str
    # Where the sale came from. A client that needs to treat an online order differently -
    # the dashboard wants to point at the ones waiting for payment - should be told, rather
    # than infer it from whether a customer or a user happens to be attached.
    source: str = "pos"
    customer_name: str | None
    currency_code: str
    subtotal: Decimal
    discount: Decimal
    tax: Decimal
    total: Decimal
    tip: Decimal = Decimal("0.00")
    loyalty_awarded: int = 0
    redeemed_points: int = 0
    order_type: str = "takeaway"
    table_id: UUID | None = None
    # Reservation / deposit state. ``amount_paid`` is the sum of settled
    # payments (the deposit plus anything collected since) and ``balance_due``
    # is what is still owed before the order can be completed.
    deposit: Decimal = Decimal("0.00")
    amount_paid: Decimal = Decimal("0.00")
    balance_due: Decimal = Decimal("0.00")
    pickup_at: datetime | None = None
    pickup_note: str | None = None
    reservation_expires_at: datetime | None = None
    stock_held: bool = False
    delivery_status: str = "none"
    driver_name: str | None = None
    delivery_address: str | None = None
    delivery_notes: str | None = None
    assigned_at: datetime | None = None
    delivered_at: datetime | None = None
    created_at: datetime
    paid_at: datetime | None
    # When the sale was keyed in, which is what a shift reconciles against. It
    # differs from ``paid_at`` only on a backdated sale.
    recorded_at: datetime | None = None
    refunded_amount: Decimal = Decimal("0.00")
    customer: CustomerBriefRead | None = None
    items: list[OrderItemRead]
    payments: list[PaymentRead]
    tenders: list["OrderTenderRead"]
    tendered_base_amount: Decimal
    change_amount: Decimal
    change_currency_code: str | None


class OrderTenderRead(APIModel):
    id: UUID
    order_id: UUID
    kind: Literal["payment", "change"]
    method: str
    currency_code: str
    amount: Decimal
    base_amount: Decimal
    exchange_rate: Decimal
    created_at: datetime


class OrderSettlementRead(APIModel):
    """A settled order plus how it was settled.

    ``provider`` means ChamaPay confirmed the payment on the spot; ``manual``
    means a manager recorded it after checking the money themselves.
    """

    order: OrderRead
    settled_by: Literal["provider", "manual"]


def held_line_key(product_id: UUID, variant_id: UUID | None, modifiers: list | None, seat: int | None = None) -> str:
    """Stable identity for a held line: product + variant + the set of modifiers.

    The same product with different options (a large oat latte vs a small one) is
    a distinct line, so uniqueness, merge and split all key on this instead of
    the product alone. ``seat`` is part of the identity too, so two identical
    drinks ordered by different seats stay distinct; course is not, so a line can
    be re-coursed without forking it. Accepts modifier objects (``.name``) or
    snapshot dicts.
    """
    names = ",".join(sorted((entry.name if hasattr(entry, "name") else entry.get("name", "")) for entry in (modifiers or [])))
    suffix = f":s{seat}" if seat else ""
    return f"{product_id}:{variant_id or ''}:{names}{suffix}"


class HeldItemRequest(BaseModel):
    product_id: UUID
    variant_id: UUID | None = None
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)
    modifiers: list[ModifierSelectionInput] = Field(default_factory=list, max_length=50)
    seat: int | None = Field(default=None, ge=1, le=1000)
    course: str | None = Field(default=None, max_length=40)


class HeldOrderCreateRequest(BaseModel):
    label: str | None = Field(default=None, max_length=120)
    order_type: Literal["dine_in", "takeaway", "delivery"] = "takeaway"
    table_id: UUID | None = None
    items: list[HeldItemRequest] = Field(min_length=1, max_length=100)

    @field_validator("items")
    @classmethod
    def require_unique_lines(cls, value: list[HeldItemRequest]) -> list[HeldItemRequest]:
        keys = [held_line_key(item.product_id, item.variant_id, item.modifiers, item.seat) for item in value]
        if len(keys) != len(set(keys)):
            raise ValueError("Each product variant and add-on combination can appear only once per held order")
        return value


class HeldOrderMergeRequest(BaseModel):
    into_id: UUID


class HeldOrderTransferRequest(BaseModel):
    table_id: UUID | None = None


class HeldOrderSplitRequest(BaseModel):
    items: list[HeldItemRequest] = Field(min_length=1, max_length=100)
    table_id: UUID | None = None

    @field_validator("items")
    @classmethod
    def require_unique_lines(cls, value: list[HeldItemRequest]) -> list[HeldItemRequest]:
        keys = [held_line_key(item.product_id, item.variant_id, item.modifiers, item.seat) for item in value]
        if len(keys) != len(set(keys)):
            raise ValueError("Each product variant and add-on combination can appear only once per split")
        return value


class HeldOrderUpdateRequest(BaseModel):
    status: Literal["open", "served"]


class HeldOrderFireRequest(BaseModel):
    # Fire every unfired line in this course, or all unfired lines when omitted.
    course: str | None = Field(default=None, max_length=40)


class HeldLineUpdateRequest(BaseModel):
    # Identify the line by its current key; set its seat and/or course.
    line_key: str = Field(min_length=1, max_length=400)
    seat: int | None = Field(default=None, ge=1, le=1000)
    course: str | None = Field(default=None, max_length=40)


class HeldItemRead(APIModel):
    product_id: UUID
    variant_id: UUID | None = None
    variant_name: str | None = None
    attributes: dict[str, Any] | None = None
    modifiers: list[dict[str, Any]] | None = None
    line_key: str
    product_name: str
    sku: str
    unit_price: Decimal
    quantity: float
    line_total: Decimal
    seat: int | None = None
    course: str | None = None
    fired_at: str | None = None


class HeldOrderRead(APIModel):
    id: UUID
    store_id: UUID
    created_by: UUID | None = None
    cashier_name: str | None = None
    label: str | None
    order_type: str = "takeaway"
    table_id: UUID | None = None
    status: str = "open"
    source: str = "pos"
    # Present only for public submissions: the token the customer uses to follow
    # their own order. Staff-facing lists simply carry it through.
    public_token: str | None = None
    customer_note: str | None = None
    payment_status: str = "unpaid"
    payment_qr_string: str | None = None
    payment_checkout_url: str | None = None
    paid_at: datetime | None = None
    created_at: datetime
    item_count: float
    subtotal: Decimal
    tax: Decimal
    total: Decimal
    items: list[HeldItemRead]


class PublicMenuVariant(APIModel):
    id: UUID
    name: str
    price: Decimal
    available: bool = True


class PublicModifier(APIModel):
    """One add-on a guest may choose. Never carries cost or stock."""

    id: UUID
    name: str
    price_delta: Decimal


class PublicModifierGroup(APIModel):
    """A product's set of add-ons, with its selection rule.

    ``is_required`` and the min/max bounds are the *shop's* rule; they are exposed
    so the storefront can enforce it, and the submit re-prices from the catalogue.
    """

    id: UUID
    name: str
    min_select: int = 0
    max_select: int = 1
    is_required: bool = False
    modifiers: list[PublicModifier] = Field(default_factory=list)


class PublicMenuItem(APIModel):
    id: UUID
    name: str
    description: str | None = None
    image: str | None = None
    price: Decimal
    category: str | None = None
    available: bool = True
    # When a product sells in sizes/options the customer picks one; the price and
    # availability above then describe the product as a whole, not a variant.
    variants: list[PublicMenuVariant] = Field(default_factory=list)
    # Add-ons the guest may choose. Empty for a product with no modifier group.
    modifier_groups: list[PublicModifierGroup] = Field(default_factory=list)
    # Optional product fields, present only when the store's display settings ask for
    # them (see StorefrontDisplayInput). ``None`` means "the shop did not choose to
    # publish this", which the storefront renders by simply leaving the row out.
    sku: str | None = None
    brand: str | None = None
    unit: str | None = None
    barcode: str | None = None
    attributes: dict[str, str] | None = None
    # The units this store holds, masked. Never the full serial: see
    # app/serial_masking.py for why the ends are kept and the middle is not.
    serials: list[str] | None = None


class PublicMenuRead(APIModel):
    store_name: str
    table_name: str | None = None
    currency_code: str
    require_online_payment: bool = False
    # How long a shopper has to pay before the order is closed and the items released.
    # Zero means the store has set no window, and the page says nothing about a deadline
    # rather than promising one that does not exist. It is only meaningful when the store
    # requires online payment.
    unpaid_order_expiry_minutes: int = 0
    # Whether the storefront offers customer chat. A store turns it off when it
    # would rather not be reached that way.
    chat_enabled: bool = True
    # Public identity of the store, so a legacy ``/order/<token>`` link can be
    # redirected to the canonical ``/<company-slug>/<store-slug>`` address
    # without a second request. ``None`` until the store has been given a slug.
    company_slug: str | None = None
    store_slug: str | None = None
    # Where the store is, and how to reach it. Both come from the store's own settings,
    # so a merchant fills them in once for receipts and their storefront gets them too.
    # Shown on the page, and the address is used for structured data, which is markedly
    # weaker without it.
    address: str | None = None
    phone: str | None = None
    email: str | None = None
    # Branding for the store page: tagline, accent preset, logo, cover, banner,
    # hours, socials, policies. ``None`` means the merchant has not set any.
    storefront: dict[str, Any] | None = None
    # The accent resolved to CSS custom-property channels, so the storefront can
    # theme itself without duplicating the preset table.
    accent_key: str | None = None
    accent_brand: str | None = None
    accent_soft: str | None = None
    # Whether the store is open right now, resolved server-side against its own
    # hours and timezone. ``None`` means no hours published, so the page shows no
    # status rather than guessing.
    is_open: bool | None = None
    timezone: str | None = None
    items: list[PublicMenuItem] = Field(default_factory=list)


class PublicStoreCardRead(APIModel):
    """One store as it appears in the public directory."""

    store_name: str
    company_slug: str
    store_slug: str
    tagline: str | None = None
    logo: str | None = None
    cover: str | None = None
    banner: str | None = None
    address: str | None = None
    # None means no hours published, so the card shows no status rather than guessing.
    is_open: bool | None = None
    # The company's business type, so the directory can label and filter by it.
    vertical: str | None = None
    # When the store last changed. The sitemap uses it as ``lastmod`` so a crawler
    # can tell a store that was just updated from one that has not moved in months.
    updated_at: datetime | None = None


class PublicStoreDirectoryRead(APIModel):
    stores: list[PublicStoreCardRead] = Field(default_factory=list)
    total: int = 0
    # Every vertical present in the directory, computed without the vertical
    # filter applied - otherwise selecting one chip would remove all the others.
    verticals: list[str] = Field(default_factory=list)


class ShopperCodeRequest(BaseModel):
    email: EmailStr


class ShopperVerifyRequest(BaseModel):
    email: EmailStr
    code: str = Field(min_length=4, max_length=10)
    # Optional sign-up profile, sent with the code that creates the account. On an
    # existing shopper only an empty field is filled, never overwritten.
    full_name: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=40)


class ShopperProfileUpdate(BaseModel):
    """Editable parts of a shopper's own profile. Email is the identity, not a field."""

    full_name: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    marketing_opt_in: bool | None = None


class ShopperAddressWrite(BaseModel):
    label: str | None = Field(default=None, max_length=60)
    recipient_name: str = Field(min_length=1, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    line1: str = Field(min_length=1, max_length=200)
    line2: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=120)
    postal_code: str | None = Field(default=None, max_length=30)
    country: str = Field(default="KH", min_length=2, max_length=2)
    is_default: bool = False


class ShopperAddressUpdate(BaseModel):
    label: str | None = Field(default=None, max_length=60)
    recipient_name: str | None = Field(default=None, min_length=1, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    line1: str | None = Field(default=None, min_length=1, max_length=200)
    line2: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, max_length=120)
    state: str | None = Field(default=None, max_length=120)
    postal_code: str | None = Field(default=None, max_length=30)
    country: str | None = Field(default=None, min_length=2, max_length=2)
    is_default: bool | None = None


class ShopperAddressRead(APIModel):
    id: UUID
    label: str | None = None
    recipient_name: str
    phone: str | None = None
    line1: str
    line2: str | None = None
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    country: str
    is_default: bool = False
    created_at: datetime


class ShopperDeleteRequest(BaseModel):
    # Requiring the address makes an accidental irreversible tap much less likely.
    confirm_email: EmailStr


class ShopperRead(APIModel):
    id: UUID
    # Optional: a shopper who signed in with Telegram has no address until one is
    # linked, and inventing a placeholder would be worse than an empty field.
    email: EmailStr | None = None
    full_name: str | None = None
    phone: str | None = None
    is_email_verified: bool = False
    marketing_opt_in: bool = False


class ShopperTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    shopper: ShopperRead


class PublicOrderStatusRead(APIModel):
    """What a customer may see about their own order - and nothing else.

    Deliberately no customer details, no row ids and nothing about any other
    order: the token proves ownership of one ticket, not of an account.
    """

    store_name: str
    label: str | None = None
    status: str
    payment_status: str
    total: Decimal
    currency_code: str
    created_at: datetime


class RepairStatusRead(APIModel):
    """What a customer may see about their own repair, keyed by the job token."""

    store_name: str
    store_phone: str | None = None
    job_number: str
    device_description: str
    issue: str
    status: str
    quote_total: Decimal | None = None
    currency_code: str
    promised_at: datetime | None = None
    received_at: datetime
    completed_at: datetime | None = None
    collected_at: datetime | None = None


class PublicOrderItemRequest(BaseModel):
    product_id: UUID
    variant_id: UUID | None = None
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)
    modifiers: list[ModifierSelectionInput] = Field(default_factory=list, max_length=50)


class PublicOrderSubmitRequest(BaseModel):
    items: list[PublicOrderItemRequest] = Field(min_length=1, max_length=100)
    customer_note: str | None = Field(default=None, max_length=500)
    # Optional: only used to email the customer their order acknowledgement.
    customer_name: str | None = Field(default=None, max_length=180)
    customer_email: EmailStr | None = None
    # A dining-table code, when the guest ordered from a table QR. It is resolved
    # server-side against *this* store; a code that does not belong here is
    # refused rather than ignored, so a dine-in order can never silently become a
    # takeaway.
    table_token: str | None = Field(default=None, max_length=64)


class StorePublicOrderSettings(BaseModel):
    enabled: bool
    token: str | None = None
    require_online_payment: bool | None = None
    # How long a prepaid online order may sit unpaid before it is closed and its shopper
    # told. Zero or None means never, which is the default: orders must not start vanishing
    # because of a deploy.
    unpaid_order_expiry_minutes: int | None = None
    # Whether the storefront chat widget is offered. None leaves it unchanged.
    chat_enabled: bool | None = None
    # Whether a customer with an email is told when the store replies.
    chat_reply_email: bool | None = None


class PublicOrderPaymentRead(APIModel):
    held_order_id: UUID
    payment_status: str = "unpaid"
    qr_string: str | None = None
    checkout_url: str | None = None
    paid: bool = False


class PublicOrderPaymentStateRead(APIModel):
    """A public order's payment state, addressed by the order's own token.

    Separate from ``PublicOrderPaymentRead`` on purpose: that one answers about a held
    ticket, and the shopper is asking about their sale.
    """

    order_token: str
    order_number: str
    # When the store will close this order if it stays unpaid, so the page can count down
    # against the same clock the job uses instead of one it invented. None when the store has
    # set no window, or the order is already settled.
    expires_at: datetime | None = None
    payment_status: str = "unpaid"
    qr_string: str | None = None
    checkout_url: str | None = None
    paid: bool = False


DINING_TABLE_STATUSES = {"available", "occupied", "reserved", "cleaning"}


def _clean_dining_status(value: str) -> str:
    cleaned = value.strip().lower()
    if cleaned not in DINING_TABLE_STATUSES:
        raise ValueError("status must be one of: " + ", ".join(sorted(DINING_TABLE_STATUSES)))
    return cleaned


class DiningAreaCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    position: int = Field(default=0, ge=0, le=10000)


class DiningAreaUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    position: int | None = Field(default=None, ge=0, le=10000)


class DiningAreaRead(APIModel):
    id: UUID
    store_id: UUID
    name: str
    position: int


class DiningTableCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    area_id: UUID | None = None
    seats: int = Field(default=2, ge=1, le=100)
    status: str = "available"
    position: int = Field(default=0, ge=0, le=10000)

    @field_validator("status", mode="after")
    @classmethod
    def validate_status(cls, value: str) -> str:
        return _clean_dining_status(value)


class DiningTableUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=40)
    area_id: UUID | None = None
    seats: int | None = Field(default=None, ge=1, le=100)
    status: str | None = None
    position: int | None = Field(default=None, ge=0, le=10000)

    @field_validator("status", mode="after")
    @classmethod
    def validate_status(cls, value: str | None) -> str | None:
        return _clean_dining_status(value) if value is not None else None


class DiningTableRead(APIModel):
    id: UUID
    store_id: UUID
    area_id: UUID | None = None
    name: str
    seats: int
    status: str
    qr_token: str | None = None
    position: int
    created_at: datetime


RESERVATION_KINDS = {"reservation", "waitlist"}
RESERVATION_STATUSES = {"booked", "waiting", "seated", "cancelled", "no_show"}


def _clean_reservation_kind(value: str) -> str:
    cleaned = value.strip().lower()
    if cleaned not in RESERVATION_KINDS:
        raise ValueError("kind must be one of: " + ", ".join(sorted(RESERVATION_KINDS)))
    return cleaned


def _clean_reservation_status(value: str) -> str:
    cleaned = value.strip().lower()
    if cleaned not in RESERVATION_STATUSES:
        raise ValueError("status must be one of: " + ", ".join(sorted(RESERVATION_STATUSES)))
    return cleaned


class ReservationCreateRequest(BaseModel):
    kind: str = "reservation"
    customer_name: str = Field(min_length=1, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    party_size: int = Field(default=2, ge=1, le=100)
    reserved_at: datetime | None = None
    duration_minutes: int = Field(default=90, ge=1, le=1440)
    table_id: UUID | None = None
    status: str | None = None
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("kind", mode="after")
    @classmethod
    def validate_kind(cls, value: str) -> str:
        return _clean_reservation_kind(value)

    @field_validator("status", mode="after")
    @classmethod
    def validate_status(cls, value: str | None) -> str | None:
        return _clean_reservation_status(value) if value is not None else None


class ReservationUpdateRequest(BaseModel):
    customer_name: str | None = Field(default=None, min_length=1, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    party_size: int | None = Field(default=None, ge=1, le=100)
    reserved_at: datetime | None = None
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    table_id: UUID | None = None
    status: str | None = None
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("status", mode="after")
    @classmethod
    def validate_status(cls, value: str | None) -> str | None:
        return _clean_reservation_status(value) if value is not None else None


class ReservationRead(APIModel):
    id: UUID
    store_id: UUID
    kind: str
    customer_name: str
    phone: str | None = None
    party_size: int
    reserved_at: datetime | None = None
    duration_minutes: int
    table_id: UUID | None = None
    table_name: str | None = None
    status: str
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class RefundItemRequest(BaseModel):
    product_id: UUID
    variant_id: UUID | None = None
    # Identifies the exact order line when a product appears more than once (e.g.
    # two combos sharing a lead component). Preferred over product/variant.
    order_item_id: UUID | None = None
    quantity: Decimal = Field(gt=0, max_digits=12, decimal_places=3)
    serial_numbers: list[str] = Field(default_factory=list, max_length=100)


class RefundCreateRequest(BaseModel):
    method: Literal["cash", "original"] = "original"
    reason: str | None = Field(default=None, max_length=255)
    items: list[RefundItemRequest] = Field(min_length=1, max_length=100)


class RefundItemRead(APIModel):
    product_id: UUID
    # The exact order line, so callers can tell apart lines that share a product
    # (e.g. two combos with the same lead component).
    order_item_id: UUID | None = None
    variant_id: UUID | None = None
    variant_name: str | None = None
    product_name: str
    sku: str
    unit_price: Decimal
    quantity: float
    line_total: Decimal


class RefundRead(APIModel):
    id: UUID
    order_id: UUID
    order_number: str | None = None
    cashier_name: str | None = None
    method: str
    reason: str | None
    currency_code: str
    subtotal: Decimal
    tax: Decimal
    total: Decimal
    item_count: float
    items: list[RefundItemRead]
    breakdown: list[dict] | None = None
    created_at: datetime


class CheckoutRead(APIModel):
    order: OrderRead
    payment: PaymentRead


class BillingCheckoutRequest(BaseModel):
    # Any active plan is purchasable; ``get_plan`` validates the code against
    # the plans table. Keeping this a plain string lets platform-created plans
    # be renewed and upgraded into instead of only Starter/Pro.
    plan_code: str = Field(min_length=1, max_length=20)
    billing_cycle: Literal["monthly", "semi_annual", "annual"] = "monthly"


class BillingScheduleRequest(BaseModel):
    plan_code: str = Field(min_length=1, max_length=20)
    keep_store_ids: list[str] = Field(default_factory=list)
    keep_member_ids: list[str] = Field(default_factory=list)


class BillingPaymentRead(APIModel):
    id: UUID
    subscription_id: UUID
    provider: str
    status: str
    amount: Decimal
    currency_code: str
    external_id: str | None
    reference_id: str
    plan_code: str | None = None
    billing_cycle: str | None = None
    # What this checkout is expected to cover (display-only projection; the
    # immutable period is set at fulfilment).
    covers_from: datetime | None = None
    covers_until: datetime | None = None
    qr_string: str | None
    checkout_url: str | None
    created_at: datetime
    approved_at: datetime | None


class BillingCheckoutRead(APIModel):
    subscription: SubscriptionRead
    payment: BillingPaymentRead


class BillingUsageRead(APIModel):
    plan_code: str
    plan_name: str
    billing_cycle: str
    period_start: datetime
    period_end: datetime | None
    transaction_limit: int
    transactions_used: int
    transactions_remaining: int


class BillingReceiptRead(APIModel):
    id: UUID
    receipt_number: str
    company_id: UUID
    subscription_id: UUID
    billing_payment_id: UUID
    plan_code: str
    billing_cycle: str
    period_start: datetime | None
    period_end: datetime | None
    amount: Decimal
    currency_code: str
    provider: str
    paid_at: datetime
    created_at: datetime


class BillingRefundCreateRequest(BaseModel):
    amount: Decimal = Field(gt=0)
    reason: str | None = Field(default=None, max_length=255)
    provider_reference: str | None = Field(default=None, max_length=255)


class BillingRefundRead(APIModel):
    id: UUID
    billing_payment_id: UUID
    company_id: UUID
    amount: Decimal
    currency_code: str
    reason: str | None
    provider_reference: str | None
    refunded_by: UUID | None
    refunded_at: datetime
    created_at: datetime


class CurrencySettingsRequest(BaseModel):
    primary_code: str = Field(min_length=3, max_length=3)
    enabled_codes: list[str] = Field(min_length=1, max_length=20)

    @field_validator("primary_code", mode="after")
    @classmethod
    def uppercase_primary(cls, value: str) -> str:
        return value.upper()

    @field_validator("enabled_codes", mode="after")
    @classmethod
    def at_most_two(cls, value: list[str]) -> list[str]:
        """A base currency plus at most one alternate.

        Dual currency is the supported shape: the tender, change, refund and
        rounding matrix is built for two, and a third is a product decision rather
        than a config toggle. Enforced here, not only in the settings UI.
        """
        cleaned = [code.strip().upper() for code in value]
        if len(set(cleaned)) > 2:
            raise ValueError("At most two currencies can be enabled: the base currency and one alternate")
        return cleaned

    @field_validator("enabled_codes", mode="after")
    @classmethod
    def uppercase_enabled(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(code.upper() for code in value))


class CompanyCurrencyRead(APIModel):
    currency: CurrencyRead
    is_enabled: bool
    is_primary: bool


class ReservationReportRow(APIModel):
    order_id: UUID
    order_number: str
    customer_name: str | None = None
    currency_code: str
    total: Decimal
    deposit: Decimal
    amount_paid: Decimal
    balance_due: Decimal
    pickup_at: datetime | None = None
    reservation_expires_at: datetime | None = None
    overdue: bool = False
    payment_failed: bool = False
    created_at: datetime


class ReservationReport(APIModel):
    generated_at: datetime
    open_count: int
    overdue_count: int
    deposits_held: Decimal
    balances_due: Decimal
    rows: list[ReservationReportRow]


class ReportTransactionRead(APIModel):
    id: UUID
    order_number: str
    status: str
    customer_name: str | None = None
    currency_code: str
    store_id: UUID | None = None
    store_name: str | None = None
    subtotal: Decimal
    discount: Decimal
    tax: Decimal
    tip: Decimal = Decimal("0.00")
    total: Decimal
    refunded_amount: Decimal = Decimal("0.00")
    items_count: int
    # Weighed goods sell in fractional quantities (1.5 kg), so this cannot be
    # an int without turning a valid mart report into a 500.
    units_count: float
    payment_method: str | None = None
    created_at: datetime


class ReportSalesComparison(APIModel):
    from_date: date
    to_date: date
    gross_sales: Decimal
    discounts: Decimal
    net_sales: Decimal
    refunds: Decimal
    net_after_refunds: Decimal
    transactions: int
    average_order: Decimal
    items_sold: float = 0


class ReportSummary(APIModel):
    from_date: date
    to_date: date
    gross_sales: Decimal
    net_sales: Decimal
    tax: Decimal
    discounts: Decimal
    transactions: int
    refunds: Decimal
    refunded_revenue: Decimal = Decimal("0.00")
    average_order: Decimal
    items_sold: float = 0
    refunds_count: int = 0
    net_after_refunds: Decimal = Decimal("0.00")
    # Devices accepted from customers in the period (trade-in / buyback intake).
    trade_in_value: Decimal = Decimal("0.00")
    trade_in_count: int = 0
    # Warranty claims filed in the period and the cost borne on them.
    warranty_claim_count: int = 0
    warranty_claim_cost: Decimal = Decimal("0.00")
    # Forward-looking run rate derived from the selected period. These are
    # estimates, not actuals, and are surfaced separately in the UI only once
    # enough days of sales exist to make a range meaningful.
    days_in_period: int = 1
    days_with_sales: int = 0
    average_daily_net: Decimal = Decimal("0.00")
    projected_next_30_days: Decimal = Decimal("0.00")
    projected_next_30_days_low: Decimal = Decimal("0.00")
    projected_next_30_days_high: Decimal = Decimal("0.00")
    projection_ready: bool = False
    previous: ReportSalesComparison | None = None
    top_products: list[dict[str, Any]] = Field(default_factory=list)
    top_combos: list[dict[str, Any]] = Field(default_factory=list)
    daily_sales: list[dict[str, Any]] = Field(default_factory=list)
    category_sales: list[dict[str, Any]] = Field(default_factory=list)
    payment_methods: list[dict[str, Any]] = Field(default_factory=list)
    transactions_detail: list[ReportTransactionRead] = Field(default_factory=list)
    # True when the window has more paid orders than the detail preview carries.
    # ``transactions`` above remains the true count.
    transactions_detail_truncated: bool = False


class AdminUserRead(APIModel):
    id: UUID
    email: EmailStr
    full_name: str
    is_active: bool
    is_email_verified: bool
    platform_role: str | None
    created_at: datetime
    company_count: int
    last_login: datetime | None = None


class AdminMembershipRead(APIModel):
    company_id: UUID
    company_name: str
    role: str
    status: str
    created_at: datetime


class AdminUserSessionRead(APIModel):
    id: UUID
    user_agent: str | None = None
    ip_address: str | None = None
    created_at: datetime
    last_used_at: datetime
    expires_at: datetime
    revoked_at: datetime | None = None
    active: bool


class AdminCompanyRead(APIModel):
    id: UUID
    name: str
    country: str
    default_currency_code: str
    aba_payway_link: str | None = None
    aba_payway_status: str = "none"
    # One entry per currency ("USD", "KHR"), each {link, status}. The USD columns
    # above are the legacy view, kept in step until every reader uses this.
    aba_payway_links: dict[str, dict] | None = None
    is_active: bool
    created_at: datetime
    store_count: int
    member_count: int
    plan_code: str | None
    subscription_status: str | None


class AdminCompanyStoreRead(APIModel):
    id: UUID
    name: str
    is_active: bool
    currency_code: str
    created_at: datetime


class AdminCompanyMemberRead(APIModel):
    user_id: UUID
    email: EmailStr
    full_name: str
    role: str
    status: str
    created_at: datetime


class AdminStoreRead(APIModel):
    id: UUID
    company_id: UUID
    company_name: str
    name: str
    address: str | None
    phone: str | None
    timezone: str
    currency_code: str
    aba_payway_link: str | None = None
    aba_payway_status: str = "none"
    # One entry per currency ("USD", "KHR"), each {link, status}. The USD columns
    # above are the legacy view, kept in step until every reader uses this.
    aba_payway_links: dict[str, dict] | None = None
    is_active: bool
    # Directory moderation context: whether ordering is on at all, and whether the
    # store may be discovered on the public Stores page.
    public_order_enabled: bool = False
    listed_in_directory: bool = False
    created_at: datetime


class AdminPlanRead(PlanRead):
    """Plan catalogue row with the number of paid periods it currently governs."""

    active_subscriptions: int = 0


class AdminSubscriptionRead(APIModel):
    id: UUID
    company_id: UUID
    company_name: str
    plan_code: str
    billing_cycle: str
    status: str
    starts_at: datetime
    ends_at: datetime | None
    created_at: datetime


class AdminCompanySubscriptionRead(APIModel):
    company_id: UUID
    company_name: str
    effective_plan_code: str
    effective_plan_name: str
    status: str
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    scheduled_plan_code: str | None = None
    transaction_limit: int = 0
    transactions_used: int = 0
    period_start: datetime | None = None
    period_end: datetime | None = None


class AdminSubscriptionActionRequest(BaseModel):
    action: Literal["grant", "extend", "revoke"]
    plan_code: str | None = Field(default=None, min_length=1, max_length=20)
    billing_cycle: Literal["monthly", "semi_annual", "annual"] = "monthly"
    days: int | None = Field(default=None, ge=1, le=3650)
    reason: str | None = Field(default=None, max_length=255)


class AdminBillingPaymentRead(APIModel):
    id: UUID
    company_id: UUID | None = None
    company_name: str | None = None
    company_is_active: bool | None = None
    # The person support should talk to about this charge. A company can have
    # several owners; the earliest-created one is reported.
    company_owner_user_id: UUID | None = None
    company_owner_name: str | None = None
    company_owner_email: EmailStr | None = None
    subscription_id: UUID
    subscription_status: str | None = None
    subscription_ends_at: datetime | None = None
    plan_code: str | None = None
    billing_cycle: str | None = None
    amount: Decimal
    currency_code: str
    provider: str
    status: str
    external_id: str | None = None
    reference_id: str
    created_at: datetime
    approved_at: datetime | None = None
    fulfilled_at: datetime | None = None
    period_start: datetime | None = None
    period_end: datetime | None = None


class AdminBillingPlanMixRead(APIModel):
    plan_code: str
    subscriptions: int
    mrr: Decimal


class AdminBillingCycleMixRead(APIModel):
    billing_cycle: str
    subscriptions: int


class AdminBillingStatusCountRead(APIModel):
    status: str
    payments: int
    amount: Decimal


class AdminBillingAnalyticsRead(APIModel):
    """Revenue and plan health for the platform's own billing."""

    mrr: Decimal = Decimal("0.00")
    arr: Decimal = Decimal("0.00")
    revenue_total: Decimal = Decimal("0.00")
    revenue_30d: Decimal = Decimal("0.00")
    refunds_total: Decimal = Decimal("0.00")
    payments_total: int = 0
    payments_paid: int = 0
    payments_pending: int = 0
    payment_success_rate: float | None = None
    active_subscriptions: int = 0
    pending_subscriptions: int = 0
    plan_mix: list[AdminBillingPlanMixRead] = Field(default_factory=list)
    cycle_mix: list[AdminBillingCycleMixRead] = Field(default_factory=list)
    status_breakdown: list[AdminBillingStatusCountRead] = Field(default_factory=list)


class AdminPlanUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=60)
    description: str | None = Field(default=None, max_length=255)
    monthly_price: Decimal | None = Field(default=None, ge=0)
    max_stores: int | None = Field(default=None, ge=1, le=1000)
    max_members: int | None = Field(default=None, ge=1, le=100000)
    transaction_limit: int | None = Field(default=None, ge=0, le=100000000)
    capabilities: dict[str, bool] | None = None
    is_active: bool | None = None

    @field_validator("capabilities")
    @classmethod
    def known_capabilities(cls, value: dict[str, bool] | None) -> dict[str, bool] | None:
        if value is None:
            return value
        unknown = sorted(set(value) - set(FEATURE_CATALOG))
        if unknown:
            raise ValueError(f"Unknown plan capabilities: {', '.join(unknown)}")
        return value


class AdminPlanCreateRequest(BaseModel):
    code: str = Field(min_length=2, max_length=20, pattern=r"^[a-z0-9]+(?:[-_][a-z0-9]+)*$")
    name: str = Field(min_length=2, max_length=60)
    description: str | None = Field(default=None, max_length=255)
    monthly_price: Decimal = Field(default=Decimal("0.00"), ge=0)
    max_stores: int = Field(default=1, ge=1, le=1000)
    max_members: int = Field(default=1, ge=1, le=100000)
    transaction_limit: int = Field(default=0, ge=0, le=100000000)
    capabilities: dict[str, bool] = Field(default_factory=dict)
    is_active: bool = True

    @field_validator("code", mode="before")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("capabilities")
    @classmethod
    def known_capabilities(cls, value: dict[str, bool]) -> dict[str, bool]:
        unknown = sorted(set(value) - set(FEATURE_CATALOG))
        if unknown:
            raise ValueError(f"Unknown plan capabilities: {', '.join(unknown)}")
        return value

    @model_validator(mode="after")
    def zero_price_policy(self) -> "AdminPlanCreateRequest":
        if self.code == "free":
            if self.monthly_price != 0:
                raise ValueError("The Free plan must have a zero price")
        elif self.monthly_price <= 0:
            raise ValueError("Paid plans need a price above zero; use the Free plan for a zero-price tier")
        return self


class AdminAuditLogRead(APIModel):
    id: UUID
    actor_user_id: UUID
    actor_email: EmailStr
    action: str
    entity_type: str
    entity_id: UUID | None
    details: dict[str, Any] | None
    created_at: datetime


class AdminActivityRead(APIModel):
    """One row in the unified platform activity feed.

    Merges cross-tenant ``PlatformActivity`` events with platform-admin
    ``AuditLog`` actuations so the control room shows everything happening on
    the platform, not just admin changes.
    """

    id: UUID
    source: Literal["platform", "admin"]
    event_type: str
    title: str
    actor_email: str | None = None
    user_id: UUID | None = None
    company_id: UUID | None = None
    store_id: UUID | None = None
    entity_type: str | None = None
    entity_id: UUID | None = None
    details: dict[str, Any] | None = None
    created_at: datetime


class AdminUserDetailRead(APIModel):
    """Everything the control room needs to understand one account."""

    id: UUID
    email: EmailStr
    full_name: str
    is_active: bool
    is_email_verified: bool
    platform_role: str | None
    created_at: datetime
    last_login: datetime | None = None
    company_count: int
    memberships: list[AdminMembershipRead] = Field(default_factory=list)
    sessions: list[AdminUserSessionRead] = Field(default_factory=list)
    recent_activity: list[AdminActivityRead] = Field(default_factory=list)


class AdminCompanyDetailRead(APIModel):
    """Business health of one tenant: people, plan, money and activity."""

    id: UUID
    name: str
    country: str
    vertical: str
    default_currency_code: str
    is_active: bool
    created_at: datetime
    store_count: int
    active_store_count: int
    member_count: int
    active_member_count: int
    customer_count: int
    product_count: int
    plan_code: str | None = None
    subscription_status: str | None = None
    billing_cycle: str | None = None
    subscription_ends_at: datetime | None = None
    revenue_total: Decimal = Decimal("0.00")
    orders_total: int = 0
    gmv_total: Decimal = Decimal("0.00")
    gmv_currency: str = "USD"
    last_activity: datetime | None = None
    stores: list[AdminCompanyStoreRead] = Field(default_factory=list)
    members: list[AdminCompanyMemberRead] = Field(default_factory=list)
    recent_activity: list[AdminActivityRead] = Field(default_factory=list)


class AdminOverviewRead(APIModel):
    users: int
    active_users: int
    companies: int
    active_companies: int
    stores: int
    active_stores: int
    paid_subscriptions: int
    pending_subscriptions: int
    # Business KPIs surfaced on the overview dashboard.
    new_users_7d: int = 0
    new_users_30d: int = 0
    new_companies_30d: int = 0
    active_users_30d: int = 0
    orders_total: int = 0
    orders_30d: int = 0
    gmv_30d: Decimal = Decimal("0.00")
    gmv_currency: str = "USD"
    platform_revenue_total: Decimal = Decimal("0.00")
    platform_revenue_30d: Decimal = Decimal("0.00")
    mrr: Decimal = Decimal("0.00")


class AdminFunnelStageRead(APIModel):
    key: str
    label: str
    count: int
    conversion_from_previous: float | None = None
    conversion_from_start: float | None = None


class AdminFunnelEmailRead(APIModel):
    """How one automated drip step performed: delivered vs. moved on.

    ``advanced`` counts recipients whose first advancement event landed within
    ``window_days`` of that specific send, so a multi-step stage is not
    double-counted by its later email.
    """

    step_id: str
    audience: str
    subject: str
    delivered: int = 0
    advanced: int = 0
    rate: float | None = None
    window_days: int = 7


class AdminTimeToFirstSaleRead(APIModel):
    """How long activation takes: company creation → first paid sale.

    ``median_hours`` and ``p90_hours`` are ``None`` when no company in the
    selected window has recorded a paid sale yet.
    """

    sample: int = 0
    median_hours: float | None = None
    p90_hours: float | None = None


class AdminFunnelRead(APIModel):
    """Signup-to-first-sale activation funnel across the platform."""

    window_days: int | None = None
    stages: list[AdminFunnelStageRead] = Field(default_factory=list)
    stalled_signups: int = 0
    stalled_workspaces: int = 0
    # Time to activation, so the guided setup's impact is measurable over time.
    time_to_first_sale: AdminTimeToFirstSaleRead = Field(default_factory=AdminTimeToFirstSaleRead)
    # Per-step drip performance, so an operator can see which email moves people.
    email: list[AdminFunnelEmailRead] = Field(default_factory=list)


class AdminJourneyStageRead(APIModel):
    """One stage of the cohort activation funnel.

    ``authoritative`` is False for stages only the browser can observe (opening
    the setup wizard). Those explain the journey; they are never the number a
    conversion rate is based on.

    ``stalled`` is the count that reached the previous stage but not this one;
    ``not_reached`` is the count that never reached this stage at all (including
    merchants who stopped earlier). ``observed`` are backed by a row or an event
    and ``inferred`` were carried forward from a later milestone, so a derived
    count is never presented as a measurement.
    """

    key: str
    label: str
    count: int = 0
    authoritative: bool = True
    from_previous: float | None = None
    from_start: float | None = None
    median_seconds: float | None = None
    p90_seconds: float | None = None
    stalled: int = 0
    not_reached: int = 0
    observed: int = 0
    inferred: int = 0
    # 95% Wilson interval for ``from_start``. A point rate on a few merchants is
    # not a result, and the UI shows the range beside it.
    ci_low: float | None = None
    ci_high: float | None = None
    sample_too_small: bool = False
    not_reached_mature: int = 0


class AdminJourneyFunnelRead(APIModel):
    """Signups created in the window and how far that cohort progressed."""

    window_days: int
    cohort: str = "signups"
    total: int = 0
    # Sign-ups at least ``maturity_days`` old. The rest have not had a fair
    # chance, so the page shows them but does not call them stalled yet.
    mature_total: int = 0
    maturity_days: int = 7
    # Below ``min_cohort`` every rate is a point estimate; the page says so.
    sample_too_small: bool = False
    min_cohort: int = 50
    stages: list[AdminJourneyStageRead] = Field(default_factory=list)


class AdminJourneyBreakdownGroupRead(APIModel):
    """One dimension value with the same funnel computed inside it."""

    key: str
    total: int = 0
    sample_too_small: bool = False
    stages: list[AdminJourneyStageRead] = Field(default_factory=list)


class AdminJourneyBreakdownRead(APIModel):
    """The cohort funnel split by a company dimension."""

    by: str
    window_days: int
    min_cohort: int = 50
    groups: list[AdminJourneyBreakdownGroupRead] = Field(default_factory=list)


class AdminJourneyStalledMerchantRead(APIModel):
    """One workspace that has not recorded a paid sale.

    ``stage_key`` is the furthest step reached: ``workspace_created`` (no real
    product), ``first_product`` (no shift) or ``shift_opened`` (no sale).
    """

    company_id: UUID
    company_name: str
    owner_name: str | None = None
    owner_email: str
    workspace_at: datetime
    product_at: datetime | None = None
    shift_at: datetime | None = None
    stage_key: str
    days_stalled: int = 0


class AdminJourneyStalledRead(APIModel):
    """The rescue list: workspaces created in the window with no paid sale."""

    window_days: int
    limit: int
    merchants: list[AdminJourneyStalledMerchantRead] = Field(default_factory=list)


class AdminJourneyHealthRead(APIModel):
    """Whether the telemetry pipeline is alive and current."""

    window_hours: int = 24
    events: int = 0
    sessions: int = 0
    users: int = 0
    last_event_at: str | None = None
    lag_seconds: float | None = None
    partitions: int = 0


class AdminJourneyValidationFailureRead(APIModel):
    """One form/field/rule combination that blocked a stage."""

    form: str | None = None
    field: str | None = None
    rule: str | None = None
    count: int = 0


class AdminJourneyNetworkFailureRead(APIModel):
    """One failing endpoint behind a stage, with the status the browser saw."""

    route_key: str | None = None
    endpoint_key: str | None = None
    status: str | None = None
    count: int = 0


class AdminJourneyClickRead(APIModel):
    """A dead or enraged click target. The key is stable, never a free-text label."""

    element_key: str | None = None
    count: int = 0


class AdminJourneySurveyAnswerRead(APIModel):
    """One answer bucket from the setup wizard's abandon survey.

    ``answer`` is a fixed code ("unclear", "expensive", ...) or, for "Other",
    the free text the merchant chose to send (already sanitised and capped by
    the ingest pipeline).
    """

    answer: str | None = None
    count: int = 0


class AdminJourneyDwellRead(APIModel):
    """Time spent on the stage's routes before leaving (from ``page.left``).

    The selling routes report zero samples: a register left open is not
    friction, so dwell is only measured where the merchant is filling something.
    """

    median_ms: float | None = None
    p90_ms: float | None = None
    samples: int = 0


class AdminJourneyWhyRead(APIModel):
    """Friction on one stage's routes: the "why" panel of the funnel drawer."""

    stage: str
    window_days: int = 30
    route_keys: list[str] = Field(default_factory=list)
    validation_failures: list[AdminJourneyValidationFailureRead] = Field(default_factory=list)
    network_failures: list[AdminJourneyNetworkFailureRead] = Field(default_factory=list)
    dead_clicks: list[AdminJourneyClickRead] = Field(default_factory=list)
    rage_clicks: list[AdminJourneyClickRead] = Field(default_factory=list)
    survey: list[AdminJourneySurveyAnswerRead] = Field(default_factory=list)
    survey_total: int = 0
    dwell: AdminJourneyDwellRead = Field(default_factory=AdminJourneyDwellRead)
    sample_events: int = 0
    sample_sessions: int = 0


class AdminJourneySessionRead(APIModel):
    """A session whose last known route is one of the stage's routes.

    Deliberately omits ``anonymous_id``, ``ip_hash`` and ``user_agent``: the
    drawer needs a person to follow, not a fingerprint.
    """

    id: UUID
    user_id: UUID | None = None
    company_id: UUID | None = None
    started_at: datetime
    last_seen_at: datetime
    exit_route: str | None = None
    device_type: str | None = None
    browser: str | None = None
    locale: str | None = None
    source: str = "web"
    events: int = 0


class AdminJourneySessionsRead(APIModel):
    """Sessions that stopped at a stage, most recent first."""

    stage: str
    window_days: int = 30
    route_keys: list[str] = Field(default_factory=list)
    limit: int = 50
    sessions: list[AdminJourneySessionRead] = Field(default_factory=list)


class AdminJourneyTimelineEventRead(APIModel):
    """One ordered event in a session. Properties are stored already sanitised."""

    occurred_at: datetime
    name: str
    route_key: str | None = None
    element_key: str | None = None
    duration_ms: int | None = None
    properties: dict[str, Any] = Field(default_factory=dict)


class AdminJourneyTimelineRead(APIModel):
    """The read-only "replay lite": one session's events in time order."""

    id: UUID
    user_id: UUID | None = None
    company_id: UUID | None = None
    started_at: datetime
    last_seen_at: datetime
    exit_route: str | None = None
    device_type: str | None = None
    browser: str | None = None
    locale: str | None = None
    source: str = "web"
    truncated: bool = False
    events: list[AdminJourneyTimelineEventRead] = Field(default_factory=list)


class AdminJourneyDigestRead(APIModel):
    """One stored AI digest, with the evidence it cited and the human decision.

    ``validator`` is the trust label the UI shows: ``fallback`` means the model
    was unavailable or unsupported, so the text came from deterministic rules.
    ``stale`` means the live evidence no longer hashes to ``input_hash``, so the
    narrative predates the data under it.
    """

    id: UUID
    created_at: datetime
    kind: str = "digest"
    window_days: int
    stage_key: str | None = None
    title: str
    summary: str
    severity: str = "low"
    confidence: float | None = None
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    payload: dict[str, Any] = Field(default_factory=dict)
    prompt_version: str
    provider: str | None = None
    model: str | None = None
    input_hash: str
    validator: str
    stale: bool = False
    decision: Literal["accepted", "rejected"] | None = None
    decided_by: UUID | None = None
    decided_at: datetime | None = None
    decision_note: str | None = None


class AdminJourneyDigestDecisionRequest(APIModel):
    """A human verdict on a digest. The note is optional but stored verbatim."""

    decision: Literal["accepted", "rejected"]
    note: str | None = Field(default=None, max_length=500)


class AdminJourneyStepReviewRead(APIModel):
    """One stored step review: deterministic evidence plus cited proposals.

    ``validator`` is the trust label: ``fallback`` means the model was
    unavailable or unsupported, so the proposals came from deterministic rules.
    An accepted review can create a draft experiment; nothing is applied here.
    ``stale`` means the live analysis no longer hashes to ``input_hash``.
    """

    id: UUID
    created_at: datetime
    kind: str = "step_review"
    window_days: int
    stage_key: str | None = None
    title: str
    summary: str
    severity: str = "low"
    confidence: float | None = None
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    payload: dict[str, Any] = Field(default_factory=dict)
    prompt_version: str
    provider: str | None = None
    model: str | None = None
    input_hash: str
    validator: str
    stale: bool = False
    decision: Literal["accepted", "rejected"] | None = None
    decided_by: UUID | None = None
    decided_at: datetime | None = None
    decision_note: str | None = None


class AdminJourneyStepReviewDecisionRequest(APIModel):
    """A human verdict on a step review. The note is optional but stored verbatim."""

    decision: Literal["accepted", "rejected"]
    note: str | None = Field(default=None, max_length=500)


class AdminActivationExperimentRead(APIModel):
    """A draft activation experiment. ``status`` is always ``draft`` when created here."""

    id: UUID
    created_at: datetime
    hypothesis: str
    stage_key: str
    primary_metric: str
    guardrails: list[str] = Field(default_factory=list)
    variant: dict[str, Any] = Field(default_factory=dict)
    status: str = "draft"
    started_at: datetime | None = None
    ended_at: datetime | None = None
    result: dict[str, Any] | None = None
    insight_id: UUID | None = None


class AdminActivationExperimentCreateRequest(APIModel):
    """Create one draft from an accepted proposal. Index is zero-based."""

    insight_id: UUID
    proposal_index: int = Field(ge=0, le=4)


class AdminSalesSummaryRead(APIModel):
    orders_total: int = 0
    orders_window: int = 0
    gmv_total: Decimal = Decimal("0.00")
    gmv_window: Decimal = Decimal("0.00")
    gmv_currency: str = "USD"
    average_order_value: Decimal = Decimal("0.00")
    refunds_window: Decimal = Decimal("0.00")
    refund_count_window: int = 0


class AdminSalesRankRead(APIModel):
    id: UUID
    name: str
    orders: int
    gmv: Decimal


class AdminSalesProductRead(APIModel):
    product_name: str
    sku: str
    quantity: Decimal
    revenue: Decimal


class AdminSalesMethodRead(APIModel):
    method: str
    orders: int
    amount: Decimal


class AdminInventorySummaryRead(APIModel):
    inventory_value: Decimal = Decimal("0.00")
    low_stock_count: int = 0
    out_of_stock_count: int = 0
    active_products: int = 0


class AdminSalesAnalyticsRead(APIModel):
    """Platform-wide sales and inventory picture for a rolling window."""

    window_days: int
    summary: AdminSalesSummaryRead
    top_companies: list[AdminSalesRankRead] = Field(default_factory=list)
    top_stores: list[AdminSalesRankRead] = Field(default_factory=list)
    top_products: list[AdminSalesProductRead] = Field(default_factory=list)
    payment_methods: list[AdminSalesMethodRead] = Field(default_factory=list)
    inventory: AdminInventorySummaryRead


class AdminSearchUserRead(APIModel):
    id: UUID
    email: EmailStr
    full_name: str
    platform_role: str | None = None
    is_active: bool
    is_email_verified: bool


class AdminSearchCompanyRead(APIModel):
    id: UUID
    name: str
    country: str
    is_active: bool
    plan_code: str | None = None


class AdminSearchStoreRead(APIModel):
    id: UUID
    name: str
    company_id: UUID
    company_name: str
    is_active: bool


class AdminSearchRead(APIModel):
    query: str
    users: list[AdminSearchUserRead] = Field(default_factory=list)
    companies: list[AdminSearchCompanyRead] = Field(default_factory=list)
    stores: list[AdminSearchStoreRead] = Field(default_factory=list)


class AdminRetentionWeekRead(APIModel):
    week_start: date
    active_stores: int = 0
    active_users: int = 0
    orders: int = 0
    gmv: Decimal = Decimal("0.00")


class AdminRetentionCohortRead(APIModel):
    cohort_start: date
    companies: int = 0
    activated: int = 0
    activation_rate: float | None = None


class AdminRetentionRead(APIModel):
    """Engagement over time and signup-cohort activation."""

    weeks: int
    gmv_currency: str = "USD"
    active_companies: int = 0
    repeat_rate: float | None = None
    average_orders_per_active_company: float = 0.0
    weekly: list[AdminRetentionWeekRead] = Field(default_factory=list)
    cohorts: list[AdminRetentionCohortRead] = Field(default_factory=list)


class AdminAttentionItemRead(APIModel):
    kind: str
    label: str
    count: int = 0
    severity: str = "warning"
    page: str | None = None


class AdminAttentionRead(APIModel):
    """Things the platform team should act on right now."""

    generated_at: datetime
    items: list[AdminAttentionItemRead] = Field(default_factory=list)


class AdminHealthCheckRead(APIModel):
    """Current state of one probed dependency."""

    name: str
    label: str
    category: str
    severity: str
    status: str
    summary: str | None = None
    detail: str | None = None
    latency_ms: int | None = None
    consecutive_failures: int = 0
    checked_at: datetime
    changed_at: datetime


class AdminHealthEventRead(APIModel):
    """One dependency transition, newest first on the read model."""

    id: UUID
    check_name: str
    previous_status: str | None = None
    status: str
    summary: str | None = None
    detail: str | None = None
    created_at: datetime


class AdminSystemHealthRead(APIModel):
    """The platform's own health snapshot.

    ``stale`` means the sweep worker has not run recently, which is itself a
    finding: a green board nobody is refreshing is worse than a red one.
    """

    generated_at: datetime
    overall_status: str = "unknown"
    stale: bool = False
    last_checked_at: datetime | None = None
    checks: list[AdminHealthCheckRead] = Field(default_factory=list)
    events: list[AdminHealthEventRead] = Field(default_factory=list)


class AdminUserUpdateRequest(BaseModel):
    is_active: bool | None = None
    platform_role: Literal["admin", "super_admin"] | None = None


class AdminPaymentLinkCurrencyRead(APIModel):
    """One saved ABA PayWay link, per currency.

    The map is the source of truth in checkout, and a merchant may hold a USD and
    a KHR link at once. The legacy USD columns cannot answer for the riel one, so
    the admin table reads this instead of assuming every link is a dollar link.
    """

    currency: str
    link: str
    status: str


class AdminPaymentLinkCompanyRead(APIModel):
    id: UUID
    name: str
    aba_payway_link: str | None
    aba_payway_status: str
    links: list[AdminPaymentLinkCurrencyRead] = Field(default_factory=list)
    store_count: int = 0
    created_at: datetime


class AdminPaymentLinkStoreRead(APIModel):
    id: UUID
    company_id: UUID
    company_name: str
    name: str
    aba_payway_link: str | None
    aba_payway_status: str
    links: list[AdminPaymentLinkCurrencyRead] = Field(default_factory=list)
    created_at: datetime


class AdminPaymentLinksRead(APIModel):
    companies: list[AdminPaymentLinkCompanyRead] = Field(default_factory=list)
    stores: list[AdminPaymentLinkStoreRead] = Field(default_factory=list)


class AdminPaymentLinkUpdateRequest(BaseModel):
    aba_payway_status: Literal["none", "pending", "active"]
    currency: str | None = Field(default=None, max_length=3)


class AdminPaymentLinkVerifyRequest(BaseModel):
    """Which saved link to re-validate. Omitted means every currency."""

    currency: str | None = Field(default=None, max_length=3)


class AdminPaymentLinkVerifyItem(APIModel):
    currency: str
    status: str
    ok: bool
    message: str


class AdminPaymentLinkVerifyRead(APIModel):
    scope: str
    id: UUID
    name: str
    ok: bool
    results: list[AdminPaymentLinkVerifyItem] = Field(default_factory=list)
    links: list[AdminPaymentLinkCurrencyRead] = Field(default_factory=list)


class AdminPaymentLinkSetRequest(BaseModel):
    """Replace one currency's link on a merchant's behalf.

    The link is required and non-empty: support corrects a wrong link, it does
    not silently disconnect a merchant mid-support-call.
    """

    currency: str = Field(min_length=3, max_length=3)
    link: str = Field(min_length=1, max_length=255)


class AdminPaymentTestRead(APIModel):
    """The outcome of a manual payment test, and whether it paged anyone."""

    status: str
    summary: str
    notified: bool = False


class AdminPaymentLinkStatusRead(APIModel):
    scope: str
    id: UUID
    name: str
    aba_payway_link: str | None
    aba_payway_status: str
    links: list[AdminPaymentLinkCurrencyRead] = Field(default_factory=list)


class ChmabaPaySettingsRead(APIModel):
    mode: str
    api_url: str
    platform_store_id: str | None = None
    resolved_platform_store_id: str | None = None
    api_key_set: bool = False
    webhook_secret_set: bool = False
    api_key_preview: str | None = None
    webhook_secret_preview: str | None = None
    environment: str = "development"


class ChmabaPaySettingsUpdateRequest(BaseModel):
    mode: Literal["mock", "live"] | None = None
    api_url: str | None = Field(default=None, max_length=300)
    api_key: str | None = Field(default=None, max_length=300)
    webhook_secret: str | None = Field(default=None, max_length=300)
    platform_store_id: str | None = Field(default=None, max_length=80)


class ChmabaPaySecretRevealRequest(BaseModel):
    field: Literal["api_key", "webhook_secret"]


class ChmabaPaySecretRevealRead(APIModel):
    field: str
    value: str | None = None


class AISettingsRead(APIModel):
    """Effective AI drafting configuration. The key is never returned raw."""

    provider: str | None = None
    model: str | None = None
    base_url: str | None = None
    api_key_set: bool = False
    api_key_preview: str | None = None
    providers: list[dict[str, str]] = Field(default_factory=list)
    prices: dict[str, list[float]] = Field(default_factory=dict)


class AISettingsUpdateRequest(BaseModel):
    provider: Literal["openai", "deepseek", "anthropic"] | None = None
    model: str | None = Field(default=None, max_length=120)
    base_url: str | None = Field(default=None, max_length=300)
    api_key: str | None = Field(default=None, max_length=300)
    prices: dict[str, list[float]] | None = None


class AISecretRevealRead(APIModel):
    value: str | None = None


class AIDraftRequest(BaseModel):
    instruction: str = Field(min_length=3, max_length=2000)
    audience: str | None = Field(default=None, max_length=60)
    tone: str | None = Field(default=None, max_length=60)


class AIDraftRead(APIModel):
    subject: str
    body_html: str
    provider: str | None = None
    model: str | None = None


class AITestRead(APIModel):
    """Outcome of a small probe request against the configured AI provider."""

    ok: bool
    provider: str | None = None
    model: str | None = None
    detail: str | None = None


class SupportArticleRead(APIModel):
    """One step-by-step help article."""

    id: str
    title: str
    verticals: list[str] = Field(default_factory=list)
    roles: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    tip: str | None = None


class SupportSectionRead(APIModel):
    """A themed group of help articles, already filtered for the caller."""

    id: str
    title: str
    blurb: str
    articles: list[SupportArticleRead] = Field(default_factory=list)


class SupportStarterPromptsRead(APIModel):
    """Suggested questions shown when the help surface opens."""

    prompts: list[str] = Field(default_factory=list)


class SupportChatMessage(BaseModel):
    role: Literal["user", "assistant"] = "user"
    content: str = Field(min_length=1, max_length=2000)


class SupportChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    history: list[SupportChatMessage] = Field(default_factory=list)
    conversation_id: UUID | None = None
    language: Literal["en", "km"] = "en"


class SupportChatRead(APIModel):
    answer: str
    provider: str | None = None
    model: str | None = None
    guide_ids: list[str] = Field(default_factory=list)
    conversation_id: UUID | None = None


class SupportMessageRead(APIModel):
    id: UUID
    role: str
    content: str
    guide_ids: list[str] | None = None
    created_at: datetime


class SupportConversationRead(APIModel):
    id: UUID
    title: str | None = None
    created_at: datetime
    updated_at: datetime


class SupportConversationDetailRead(APIModel):
    id: UUID
    title: str | None = None
    messages: list[SupportMessageRead] = Field(default_factory=list)


class SupportEscalationRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    topic: str | None = Field(default=None, max_length=40)
    contact_email: EmailStr | None = None
    history: list[SupportChatMessage] = Field(default_factory=list)
    guide_ids: list[str] = Field(default_factory=list)
    conversation_id: UUID | None = None
    attachment_ids: list[UUID] = Field(default_factory=list, max_length=5)


class SupportEscalationRead(APIModel):
    received: bool
    priority: bool = False
    detail: str


class SupportTicketRead(APIModel):
    id: UUID
    reference: str
    question: str
    status: str
    resolution_note: str | None = None
    created_at: datetime
    resolved_at: datetime | None = None


class SupportTicketAttachmentRead(APIModel):
    """A reference image on a ticket or one of its messages."""

    id: UUID
    url: str
    content_type: str | None = None
    byte_size: int
    original_filename: str | None = None
    created_at: datetime


class SupportTicketMessageRead(APIModel):
    id: UUID
    author_type: str
    body: str
    created_at: datetime
    attachments: list[SupportTicketAttachmentRead] = Field(default_factory=list)


class SupportTicketDetailRead(SupportTicketRead):
    attachments: list[SupportTicketAttachmentRead] = Field(default_factory=list)
    messages: list[SupportTicketMessageRead] = Field(default_factory=list)


class SupportTicketReplyRequest(BaseModel):
    body: str = Field(min_length=1, max_length=4000)
    attachment_ids: list[UUID] = Field(default_factory=list, max_length=5)


class SupportTicketUpdateRequest(BaseModel):
    status: Literal["open", "pending", "resolved", "closed"]
    resolution_note: str | None = Field(default=None, max_length=1000)


class SupportTicketAiDraftRequest(BaseModel):
    """Ask the assistant to rewrite (or start) a reply for a ticket."""

    body: str = Field(default="", max_length=4000)
    instruction: str | None = Field(default=None, max_length=500)
    tone: str | None = Field(default=None, max_length=60)


class SupportTicketAiDraftRead(APIModel):
    body: str
    provider: str | None = None
    model: str | None = None


class SupportTicketAiSuggestRead(APIModel):
    """A grounded suggested reply, plus whether the help corpus covered it."""

    body: str
    matched: bool = False
    guide_ids: list[str] = Field(default_factory=list)
    provider: str | None = None
    model: str | None = None


# --- Live support chat -------------------------------------------------------
#
# A support thread carries the same shape on both sides; only the fields the
# viewer may see differ (an agent sees internal notes and the merchant contact,
# a merchant sees the assigned agent's name). ``unread_count`` is always "for the
# viewer's side", so the client never has to know which counter to read.


class SupportChatAttachmentRead(APIModel):
    url: str
    name: str | None = None
    content_type: str | None = None
    byte_size: int = 0


class SupportChatMessageRead(APIModel):
    id: UUID
    seq: int
    author_type: str
    kind: str
    body: str | None = None
    attachment: SupportChatAttachmentRead | None = None
    guide_ids: list[str] = Field(default_factory=list)
    author_user_id: UUID | None = None
    author_name: str | None = None
    deleted_at: datetime | None = None
    created_at: datetime


class SupportChatConversationSummary(APIModel):
    id: UUID
    reference: str
    subject: str | None = None
    status: str
    priority: bool = False
    assigned_admin_id: UUID | None = None
    assigned_admin_name: str | None = None
    # Merchant-side identity, only populated for the ops inbox.
    merchant_name: str | None = None
    merchant_email: str | None = None
    company_name: str | None = None
    store_name: str | None = None
    last_message_at: datetime | None = None
    last_message_preview: str | None = None
    last_message_author: str | None = None
    unread_count: int = 0
    handoff_requested_at: datetime | None = None
    # True for an ops-side view of a hand-off that arrived while nobody was
    # online: it is queued, but the group was not paged.
    offline_request: bool = False
    created_at: datetime


class SupportChatThreadRead(SupportChatConversationSummary):
    messages: list[SupportChatMessageRead] = Field(default_factory=list)
    has_more: bool = False
    internal_notes: str | None = None
    # Whether the merchant may still get an automatic answer on this thread.
    assistant_enabled: bool = False
    # Merchant-side receipt marks. A message is delivered/read when its
    # created_at is at or before these stamps; the admin thread renders
    # Sent / Delivered / Seen from them.
    merchant_delivered_at: datetime | None = None
    merchant_read_at: datetime | None = None
    # The mirror for the merchant: whether support received/read their message.
    agent_delivered_at: datetime | None = None
    agent_read_at: datetime | None = None


class AdminSupportRecipientRead(APIModel):
    """A merchant the ops inbox can start a conversation with."""

    user_id: UUID
    name: str | None = None
    email: EmailStr
    company_id: UUID
    company_name: str
    store_id: UUID | None = None
    store_name: str | None = None
    role: str
    # Set when this person already has an open thread, so the UI can say the
    # message will continue there instead of promising a brand-new chat.
    open_conversation_id: UUID | None = None


class AdminSupportStartRequest(BaseModel):
    """The first agent message on a merchant thread opened from the ops inbox."""

    user_id: UUID
    company_id: UUID
    store_id: UUID | None = None
    subject: str | None = Field(default=None, max_length=200)
    body: str = Field(min_length=1, max_length=4000)


class AdminSupportOutreachRequest(BaseModel):
    """Which merchant the ops inbox is writing to."""

    user_id: UUID
    company_id: UUID
    store_id: UUID | None = None


class AdminSupportGuideRead(APIModel):
    """A published setup guide offered from the outreach composer."""

    id: UUID
    title: str
    summary: str
    slug: str
    category_slug: str
    category_name: str
    estimated_minutes: int = 10


class AdminSupportOutreachContextRead(APIModel):
    """Where the merchant is now, shown to the agent before they write."""

    stage: str
    stage_label: str
    stage_detail: str
    next_step: str | None = None
    lines: list[str] = Field(default_factory=list)


class AdminSupportOutreachSuggestRead(APIModel):
    context: AdminSupportOutreachContextRead
    subjects: list[str]
    # ``ai`` means the provider produced these; ``fallback`` means the stage did.
    source: Literal["ai", "fallback"] = "fallback"
    notice: str | None = None
    provider: str | None = None
    model: str | None = None


class AdminSupportOutreachDraftRequest(AdminSupportOutreachRequest):
    subject: str = Field(min_length=1, max_length=200)


class AdminSupportOutreachDraftRead(APIModel):
    subject: str
    body: str
    # ``ai`` means the provider wrote it; ``fallback`` means the merchant's stage
    # did because the provider was unavailable.
    source: Literal["ai", "fallback"] = "ai"
    notice: str | None = None
    provider: str | None = None
    model: str | None = None


class SupportChatStartRequest(BaseModel):
    subject: str | None = Field(default=None, max_length=200)
    # Optional opening message, so a merchant can start from any surface.
    body: str | None = Field(default=None, max_length=4000)
    kind: Literal["text", "image", "file"] = "text"
    attachment_url: str | None = Field(default=None, max_length=500)
    attachment_name: str | None = Field(default=None, max_length=255)
    attachment_content_type: str | None = Field(default=None, max_length=100)
    attachment_byte_size: int = 0


class SupportChatSendRequest(BaseModel):
    kind: Literal["text", "image", "file"] = "text"
    body: str | None = Field(default=None, max_length=4000)
    attachment_url: str | None = Field(default=None, max_length=500)
    attachment_name: str | None = Field(default=None, max_length=255)
    attachment_content_type: str | None = Field(default=None, max_length=100)
    attachment_byte_size: int = 0


class SupportChatAskRequest(BaseModel):
    """One turn sent to the assistant inside a support thread."""

    message: str = Field(min_length=1, max_length=1000)
    language: Literal["en", "km"] = "en"
    history: list[SupportChatMessage] = Field(default_factory=list)


class SupportChatSendRead(APIModel):
    conversation: SupportChatConversationSummary
    message: SupportChatMessageRead


class SupportChatHandoffRequest(BaseModel):
    topic: str | None = Field(default=None, max_length=80)
    note: str | None = Field(default=None, max_length=1000)


class SupportChatHandoffRead(APIModel):
    """A hand-off plus whether a human was actually online to receive it."""

    conversation: SupportChatConversationSummary
    online: bool = False
    detail: str


class SupportChatAvailabilityRead(APIModel):
    """Whether any support agent is currently at the ops live-chat inbox."""

    online: bool = False
    agents_online: int = 0


class SupportChatUpdateRequest(BaseModel):
    """A partial update from the ops inbox."""

    status: Literal["ai", "waiting", "live", "resolved", "closed"] | None = None
    priority: bool | None = None
    # Explicit null clears the assignment; exclude_unset distinguishes it.
    assigned_admin_id: UUID | None = None
    internal_notes: str | None = Field(default=None, max_length=2000)


class SupportChatUnreadRead(APIModel):
    unread: int = 0


class SupportChatTypingRead(APIModel):
    typing: bool = False


class SupportChatUploadRead(APIModel):
    url: str
    kind: Literal["image", "video", "voice", "file"]
    content_type: str | None = None
    byte_size: int
    original_filename: str | None = None


class SupportFeedbackRequest(BaseModel):
    rating: Literal["up", "down"]
    question: str = Field(min_length=1, max_length=1000)
    answer: str = Field(default="", max_length=4000)
    guide_ids: list[str] = Field(default_factory=list)


class SupportFeedbackRead(APIModel):
    received: bool


class SupportQuestionCount(APIModel):
    question: str
    total: int
    down: int


class SupportFeedbackEntry(APIModel):
    rating: str
    question: str
    created_at: datetime


class AiModelUsage(APIModel):
    provider: str
    model: str
    calls: int
    prompt_tokens: int
    completion_tokens: int


class SupportInsightsRead(APIModel):
    """Roll-up of support feedback for the platform admin."""

    window_days: int
    feedback_up: int
    feedback_down: int
    satisfaction_rate: float | None = None
    escalations: int
    top_questions: list[SupportQuestionCount] = Field(default_factory=list)
    uncovered_questions: list[SupportQuestionCount] = Field(default_factory=list)
    recent_feedback: list[SupportFeedbackEntry] = Field(default_factory=list)
    ai_calls: int = 0
    ai_prompt_tokens: int = 0
    ai_completion_tokens: int = 0
    ai_estimated_cost_usd: float = 0.0
    ai_by_model: list[AiModelUsage] = Field(default_factory=list)


class SetupChecklistStepRead(APIModel):
    id: str
    title: str
    description: str
    done: bool
    href: str | None = None
    # Optional guidance for the in-app coach: an element to spotlight and a
    # matching help article. Both are advisory.
    anchor: str | None = None
    article_id: str | None = None


class SetupChecklistRead(APIModel):
    steps: list[SetupChecklistStepRead] = Field(default_factory=list)
    completed: int
    total: int
    # The journey's end state; the coach stops when this step is done.
    goal: str = "first_sale"
    next_step_id: str | None = None


class SampleProductsClearRead(APIModel):
    """Result of removing the seeded demo products from a workspace."""

    deleted: int = 0
    deactivated: int = 0


class HelpArticleRead(APIModel):
    id: str
    section_id: str
    section_title: str
    section_title_km: str | None = None
    section_blurb: str
    section_blurb_km: str | None = None
    title: str
    title_km: str | None = None
    steps: list[str] = Field(default_factory=list)
    steps_km: list[str] | None = None
    tip: str | None = None
    tip_km: str | None = None
    verticals: list[str] = Field(default_factory=list)
    roles: list[str] = Field(default_factory=list)
    position: int = 0
    is_active: bool = True
    updated_at: datetime


class HelpArticleCreateRequest(BaseModel):
    id: str = Field(min_length=1, max_length=80, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    section_id: str = Field(min_length=1, max_length=80)
    section_title: str = Field(min_length=1, max_length=160)
    section_title_km: str | None = Field(default=None, max_length=160)
    section_blurb: str = Field(min_length=1, max_length=300)
    section_blurb_km: str | None = Field(default=None, max_length=300)
    title: str = Field(min_length=1, max_length=200)
    title_km: str | None = Field(default=None, max_length=200)
    steps: list[str] = Field(min_length=1)
    steps_km: list[str] | None = None
    tip: str | None = None
    tip_km: str | None = None
    verticals: list[str] = Field(min_length=1)
    roles: list[str] = Field(min_length=1)
    position: int = 0
    is_active: bool = True

    @field_validator("verticals")
    @classmethod
    def _check_verticals(cls, value: list[str]) -> list[str]:
        unknown = sorted(set(value) - COMPANY_VERTICALS)
        if unknown:
            raise ValueError(f"unknown vertical(s): {', '.join(unknown)}")
        return value

    @field_validator("roles")
    @classmethod
    def _check_roles(cls, value: list[str]) -> list[str]:
        unknown = sorted(set(value) - set(ALL_ROLES))
        if unknown:
            raise ValueError(f"unknown role(s): {', '.join(unknown)}")
        return value


class HelpArticleUpdateRequest(BaseModel):
    section_id: str | None = Field(default=None, min_length=1, max_length=80)
    section_title: str | None = Field(default=None, min_length=1, max_length=160)
    section_title_km: str | None = Field(default=None, max_length=160)
    section_blurb: str | None = Field(default=None, min_length=1, max_length=300)
    section_blurb_km: str | None = Field(default=None, max_length=300)
    title: str | None = Field(default=None, min_length=1, max_length=200)
    title_km: str | None = Field(default=None, max_length=200)
    steps: list[str] | None = None
    steps_km: list[str] | None = None
    tip: str | None = None
    tip_km: str | None = None
    verticals: list[str] | None = None
    roles: list[str] | None = None
    position: int | None = None
    is_active: bool | None = None

    @field_validator("verticals")
    @classmethod
    def _check_verticals(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return value
        unknown = sorted(set(value) - COMPANY_VERTICALS)
        if unknown:
            raise ValueError(f"unknown vertical(s): {', '.join(unknown)}")
        return value

    @field_validator("roles")
    @classmethod
    def _check_roles(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return value
        unknown = sorted(set(value) - set(ALL_ROLES))
        if unknown:
            raise ValueError(f"unknown role(s): {', '.join(unknown)}")
        return value


GUIDE_LEVELS = ("beginner", "intermediate", "advanced")
GUIDE_STATUSES = ("draft", "published", "archived")


class GuideSection(BaseModel):
    """One block of a public guide.

    ``body`` is a list of paragraphs so the editor can keep paragraphs separate
    without storing HTML. ``steps`` renders as a numbered checklist and ``tip``
    as a callout. Every field except ``heading`` is optional, so a section can be
    a short note or a full walkthrough.
    """

    heading: str = Field(min_length=1, max_length=200)
    body: list[str] = Field(default_factory=list)
    steps: list[str] = Field(default_factory=list)
    tip: str | None = Field(default=None, max_length=600)

    @field_validator("body", "steps")
    @classmethod
    def _clean_lines(cls, value: list[str]) -> list[str]:
        return [line.strip() for line in value if line and line.strip()]

    @field_validator("tip")
    @classmethod
    def _clean_tip(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class GuideCategoryRead(APIModel):
    id: UUID
    slug: str
    name: str
    description: str
    icon: str
    accent: str
    position: int


class GuideCategoryCardRead(GuideCategoryRead):
    guide_count: int = 0


class GuideCardRead(APIModel):
    id: UUID
    slug: str
    title: str
    summary: str
    group_title: str
    level: str
    estimated_minutes: int
    hero_image_url: str | None = None
    is_featured: bool = False
    position: int = 0
    published_at: datetime | None = None
    step_count: int = 0
    category_slug: str
    category_name: str
    category_accent: str


class GuideDetailRead(GuideCardRead):
    intro: str = ""
    learning_points: list[str] = Field(default_factory=list)
    requirements: list[str] = Field(default_factory=list)
    sections: list[GuideSection] = Field(default_factory=list)
    takeaways: list[str] = Field(default_factory=list)
    seo_title: str | None = None
    seo_description: str | None = None
    previous: GuideCardRead | None = None
    next: GuideCardRead | None = None
    series: list[GuideCardRead] = Field(default_factory=list)


class GuideGroupRead(APIModel):
    title: str
    guides: list[GuideCardRead] = Field(default_factory=list)


class GuideIndexRead(APIModel):
    categories: list[GuideCategoryCardRead] = Field(default_factory=list)
    guides: list[GuideCardRead] = Field(default_factory=list)
    featured: list[GuideCardRead] = Field(default_factory=list)


class GuideCategoryPageRead(APIModel):
    category: GuideCategoryCardRead
    groups: list[GuideGroupRead] = Field(default_factory=list)
    total: int = 0


class AdminGuideCategoryRead(GuideCategoryRead):
    is_active: bool = True
    created_at: datetime
    updated_at: datetime
    guide_count: int = 0


class AdminGuideRead(APIModel):
    id: UUID
    category_id: UUID
    category_slug: str
    category_name: str
    slug: str
    title: str
    summary: str
    group_title: str
    level: str
    estimated_minutes: int
    hero_image_url: str | None = None
    intro: str = ""
    learning_points: list[str] = Field(default_factory=list)
    requirements: list[str] = Field(default_factory=list)
    sections: list[GuideSection] = Field(default_factory=list)
    takeaways: list[str] = Field(default_factory=list)
    seo_title: str | None = None
    seo_description: str | None = None
    status: str = "draft"
    is_featured: bool = False
    position: int = 0
    view_count: int = 0
    published_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class GuideCategoryCreateRequest(BaseModel):
    slug: str | None = Field(default=None, max_length=80)
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=600)
    icon: str = Field(default="Coffee", max_length=40)
    accent: str = Field(default="#b46b3e", max_length=20)
    position: int = 0
    is_active: bool = True


class GuideCategoryUpdateRequest(BaseModel):
    slug: str | None = Field(default=None, max_length=80)
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=600)
    icon: str | None = Field(default=None, max_length=40)
    accent: str | None = Field(default=None, max_length=20)
    position: int | None = None
    is_active: bool | None = None


class GuideCreateRequest(BaseModel):
    category_id: UUID
    slug: str | None = Field(default=None, max_length=160)
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(min_length=1, max_length=500)
    group_title: str = Field(default="Start here", min_length=1, max_length=80)
    level: Literal["beginner", "intermediate", "advanced"] = "beginner"
    estimated_minutes: int = Field(default=10, ge=1, le=600)
    hero_image_url: str | None = Field(default=None, max_length=500)
    intro: str = ""
    learning_points: list[str] = Field(default_factory=list)
    requirements: list[str] = Field(default_factory=list)
    sections: list[GuideSection] = Field(min_length=1)
    takeaways: list[str] = Field(default_factory=list)
    seo_title: str | None = Field(default=None, max_length=200)
    seo_description: str | None = Field(default=None, max_length=320)
    status: Literal["draft", "published", "archived"] = "draft"
    is_featured: bool = False
    position: int = 0

    @field_validator("learning_points", "requirements", "takeaways")
    @classmethod
    def _clean_strings(cls, value: list[str]) -> list[str]:
        return [line.strip() for line in value if line and line.strip()]


class GuideUpdateRequest(BaseModel):
    category_id: UUID | None = None
    slug: str | None = Field(default=None, max_length=160)
    title: str | None = Field(default=None, min_length=1, max_length=200)
    summary: str | None = Field(default=None, min_length=1, max_length=500)
    group_title: str | None = Field(default=None, min_length=1, max_length=80)
    level: Literal["beginner", "intermediate", "advanced"] | None = None
    estimated_minutes: int | None = Field(default=None, ge=1, le=600)
    hero_image_url: str | None = Field(default=None, max_length=500)
    intro: str | None = None
    learning_points: list[str] | None = None
    requirements: list[str] | None = None
    sections: list[GuideSection] | None = Field(default=None, min_length=1)
    takeaways: list[str] | None = None
    seo_title: str | None = Field(default=None, max_length=200)
    seo_description: str | None = Field(default=None, max_length=320)
    status: Literal["draft", "published", "archived"] | None = None
    is_featured: bool | None = None
    position: int | None = None

    @field_validator("learning_points", "requirements", "takeaways")
    @classmethod
    def _clean_strings(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return value
        return [line.strip() for line in value if line and line.strip()]


class MailingRecipientRead(APIModel):
    id: UUID
    email: EmailStr
    full_name: str = ""
    is_email_verified: bool = False
    created_at: datetime
    company_count: int = 0
    # "account" for a platform user, "contact" for an imported mailing contact.
    kind: str = "account"
    category_name: str | None = None


class MailingAudienceSegmentRead(APIModel):
    code: str
    label: str
    count: int
    # Contact segments only: addresses that cannot be mailed or need attention.
    registered: int = 0
    no_consent: int = 0
    suppressed: int = 0


class MailingAudienceRead(APIModel):
    segments: list[MailingAudienceSegmentRead] = Field(default_factory=list)
    recipients: list[MailingRecipientRead] = Field(default_factory=list)


class MailingTokenRead(APIModel):
    """A personalization placeholder the composer can insert."""

    token: str
    label: str
    sample: str


class EmailCatalogEntryRead(APIModel):
    """One message in the read-only inventory of everything Chmaba sends."""

    key: str
    name: str
    category: str
    audience: str
    trigger: str
    subject: str
    delivery: str


class EmailCatalogPreviewRead(APIModel):
    """A sample rendering of one system email, with example data."""

    key: str
    subject: str
    html: str


class MailingImageRead(APIModel):
    """An uploaded mailing image. ``url`` is absolute, for embedding in email."""

    url: str
    path: str
    content_type: str
    byte_size: int


class MailingDripStepRead(APIModel):
    id: str
    day_offset: int
    audience: str
    enabled: bool
    subject: str
    body_html: str


class MailingDripWindowRead(APIModel):
    start_hour: int
    end_hour: int
    weekdays_only: bool
    timezone: str


class MailingDripRead(APIModel):
    max_age_days: int
    verified_only: bool = False
    require_consent: bool = False
    max_per_run: int = 200
    send_window: MailingDripWindowRead
    steps: list[MailingDripStepRead] = Field(default_factory=list)


class MailingDripStepRequest(BaseModel):
    id: str = Field(min_length=1, max_length=60)
    day_offset: int = Field(default=1, ge=0, le=365)
    audience: str = Field(default="no_workspace", max_length=60)
    enabled: bool = True
    subject: str = Field(min_length=1, max_length=300)
    body_html: str = Field(min_length=1)


class MailingDripWindowRequest(BaseModel):
    start_hour: int = Field(default=8, ge=0, le=23)
    end_hour: int = Field(default=20, ge=1, le=24)
    weekdays_only: bool = True
    timezone: str = Field(default="Asia/Phnom_Penh", max_length=60)


class MailingDripUpdateRequest(BaseModel):
    max_age_days: int = Field(default=30, ge=1, le=365)
    verified_only: bool = False
    require_consent: bool = False
    max_per_run: int = Field(default=200, ge=1, le=500)
    send_window: MailingDripWindowRequest = Field(default_factory=MailingDripWindowRequest)
    steps: list[MailingDripStepRequest] = Field(default_factory=list, max_length=20)


class MailingDripRunRead(APIModel):
    queued: int
    skipped: int
    steps: int
    window: bool = True


class MailingQueueRunRead(APIModel):
    """Outcome of draining the send queue once."""

    processed: int
    sent: int
    failed: int
    retried: int
    skipped: int
    remaining: int


class SessionSettingsRead(APIModel):
    """Platform default and maximum sign-in session length, in minutes."""

    default_ttl_minutes: int
    max_ttl_minutes: int
    absolute_max_ttl_minutes: int


class SessionSettingsUpdateRequest(BaseModel):
    default_ttl_minutes: int | None = Field(default=None, ge=1)
    max_ttl_minutes: int | None = Field(default=None, ge=1)


class MailSenderRead(APIModel):
    """One address the composer may send as. ``reply_to`` routes replies."""

    name: str | None = None
    address: EmailStr
    reply_to: EmailStr | None = None


class MailSettingsRead(APIModel):
    """Effective outbound mail configuration. The key is never returned raw."""

    provider: str
    providers: list[dict[str, str]] = Field(default_factory=list)
    from_address: str
    from_name: str | None = None
    reply_to: str | None = None
    senders: list[MailSenderRead] = Field(default_factory=list)
    support_inbox: str | None = None
    api_key_set: bool = False
    api_key_preview: str | None = None
    webhook_secret_set: bool = False
    webhook_secret_preview: str | None = None
    smtp_host: str
    smtp_port: int
    smtp_use_tls: bool
    smtp_use_ssl: bool
    smtp_username_set: bool = False


class MailSettingsUpdateRequest(BaseModel):
    provider: Literal["smtp", "resend"] | None = None
    resend_api_key: str | None = Field(default=None, max_length=300)
    resend_webhook_secret: str | None = Field(default=None, max_length=300)
    from_address: EmailStr | None = None
    from_name: str | None = Field(default=None, max_length=120)
    reply_to: EmailStr | None = None
    senders: list[MailSenderRead] | None = None
    support_inbox: EmailStr | None = None


class MailSecretRevealRequest(BaseModel):
    field: Literal["api_key", "webhook_secret"] = "api_key"


class MailSecretRevealRead(APIModel):
    field: str
    value: str | None = None


class MailTestRequest(BaseModel):
    to: EmailStr


class MailTestRead(APIModel):
    sent: bool
    provider: str
    detail: str | None = None


class ContactCategoryRead(APIModel):
    id: UUID
    name: str
    color: str
    description: str | None = None
    contact_count: int = 0


class ContactSummaryRead(APIModel):
    total: int
    uncategorized: int
    registered: int = 0
    opted_in: int = 0
    unknown: int = 0
    opted_out: int = 0
    categories: list[ContactCategoryRead] = Field(default_factory=list)


class ContactCategoryCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    color: str = Field(default="violet", max_length=20)
    description: str | None = Field(default=None, max_length=240)


class ContactCategoryUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    color: str | None = Field(default=None, max_length=20)
    description: str | None = Field(default=None, max_length=240)


class ContactRead(APIModel):
    id: UUID
    email: EmailStr
    name: str | None = None
    phone: str | None = None
    company: str | None = None
    category_id: UUID | None = None
    category_name: str | None = None
    category_color: str | None = None
    source: str | None = None
    notes: str | None = None
    user_id: UUID | None = None
    is_registered: bool = False
    consent_source: str | None = None
    consent_at: datetime | None = None
    consent_status: str = "unknown"
    # Mailing engagement, rolled up from email_sends by address.
    sends: int = 0
    last_sent_at: datetime | None = None
    last_opened_at: datetime | None = None
    last_clicked_at: datetime | None = None
    suppressed: bool = False
    created_at: datetime
    updated_at: datetime


class ContactCreateRequest(BaseModel):
    email: EmailStr
    name: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    company: str | None = Field(default=None, max_length=160)
    category_id: UUID | None = None
    source: str | None = Field(default=None, max_length=60)
    notes: str | None = Field(default=None, max_length=4000)
    consent_confirmed: bool = False


class ContactUpdateRequest(BaseModel):
    email: EmailStr | None = None
    name: str | None = Field(default=None, max_length=160)
    phone: str | None = Field(default=None, max_length=40)
    company: str | None = Field(default=None, max_length=160)
    category_id: UUID | None = None
    source: str | None = Field(default=None, max_length=60)
    notes: str | None = Field(default=None, max_length=4000)
    consent_confirmed: bool = False


class ContactPageRead(APIModel):
    items: list[ContactRead]
    total: int
    page: int
    page_size: int
    pages: int


class ContactClickRead(APIModel):
    url: str
    clicked_at: datetime


class ContactSendRead(APIModel):
    """One delivery-log row in a contact's timeline."""

    id: UUID
    subject: str
    status: str
    source: str
    campaign_name: str | None = None
    created_at: datetime
    delivered_at: datetime | None = None
    opened_at: datetime | None = None
    clicked_at: datetime | None = None
    clicked_url: str | None = None
    clicks: list[ContactClickRead] = Field(default_factory=list)
    error: str | None = None


class ContactDetailRead(ContactRead):
    sends: list[ContactSendRead] = Field(default_factory=list)


class ContactBulkRequest(BaseModel):
    contact_ids: list[UUID] = Field(min_length=1, max_length=500)
    action: Literal["category", "delete", "unsubscribe"]
    category_id: UUID | None = None


class ContactBulkResultRead(APIModel):
    action: str
    updated: int
    skipped: int = 0


class ContactImportResultRead(APIModel):
    created: int = 0
    updated: int = 0
    skipped: int = 0
    invalid: int = 0
    categories_created: int = 0
    consented: int = 0
    errors: list[str] = Field(default_factory=list)


class EmailTemplateRead(APIModel):
    id: UUID
    name: str
    subject: str
    body_html: str
    created_at: datetime
    updated_at: datetime


class EmailTemplateCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    subject: str = Field(min_length=1, max_length=300)
    body_html: str = Field(min_length=1)


class EmailTemplateUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    subject: str | None = Field(default=None, min_length=1, max_length=300)
    body_html: str | None = Field(default=None, min_length=1)


class MailingSendRequest(BaseModel):
    subject: str = Field(min_length=1, max_length=300)
    body_html: str = Field(min_length=1)
    audience: str = Field(default="no_workspace", max_length=60)
    template_id: UUID | None = None
    min_age_hours: int | None = Field(default=24, ge=0, le=8760)
    max_age_days: int | None = Field(default=None, ge=0, le=3650)
    search: str | None = Field(default=None, max_length=120)
    limit: int = Field(default=200, ge=1, le=500)
    test_email: EmailStr | None = None
    require_consent: bool = False
    scheduled_at: datetime | None = None
    send_window: MailingDripWindowRequest | None = None
    # Which configured identity to send as, and where replies should land.
    # Both are optional; the platform default is used when omitted.
    sender_email: EmailStr | None = None
    reply_to: EmailStr | None = None


class MailingSendResultRead(APIModel):
    recipients: int
    queued: int = 0
    sent: int
    failed: int
    skipped: int
    test: bool = False
    campaign_id: UUID | None = None
    scheduled: bool = False
    scheduled_at: datetime | None = None


class EmailSendRead(APIModel):
    id: UUID
    recipient_email: EmailStr
    subject: str
    body_html: str
    from_address: str | None = None
    from_name: str | None = None
    reply_to: str | None = None
    status: str
    error: str | None = None
    template_id: UUID | None = None
    campaign_id: UUID | None = None
    campaign_name: str | None = None
    provider: str | None = None
    provider_message_id: str | None = None
    source: str = "manual"
    attempts: int = 0
    delivered_at: datetime | None = None
    opened_at: datetime | None = None
    clicked_at: datetime | None = None
    clicked_url: str | None = None
    last_attempt_at: datetime | None = None
    last_event_at: datetime | None = None
    created_at: datetime


class MailingCampaignLinkRead(APIModel):
    url: str
    clicks: int = 0


class MailingCampaignReasonRead(APIModel):
    status: str
    reason: str
    count: int = 0


class MailingCampaignRead(APIModel):
    id: UUID
    name: str
    subject: str
    audience: str
    audience_label: str | None = None
    from_address: str | None = None
    from_name: str | None = None
    reply_to: str | None = None
    recipient_count: int = 0
    scheduled_at: datetime | None = None
    released_at: datetime | None = None
    canceled_at: datetime | None = None
    send_window: MailingDripWindowRead | None = None
    created_at: datetime
    recipients: int = 0
    queued: int = 0
    delivered: int = 0
    opened: int = 0
    clicked: int = 0
    bounced: int = 0
    complained: int = 0
    failed: int = 0
    open_rate: float | None = None
    click_rate: float | None = None
    links: list[MailingCampaignLinkRead] = Field(default_factory=list)
    reasons: list[MailingCampaignReasonRead] = Field(default_factory=list)
    status: str = "sent"


class MailingCampaignPageRead(APIModel):
    items: list[MailingCampaignRead]
    total: int
    page: int
    page_size: int
    pages: int


class MailingCampaignDetailRead(MailingCampaignRead):
    body_html: str
    template_id: UUID | None = None
    require_consent: bool = False
    min_age_hours: int | None = None
    max_age_days: int | None = None


class MailingCampaignUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    subject: str | None = Field(default=None, min_length=1, max_length=300)
    body_html: str | None = Field(default=None, min_length=1)
    audience: str | None = Field(default=None, max_length=60)
    scheduled_at: datetime | None = None
    send_window: MailingDripWindowRequest | None = None
    min_age_hours: int | None = Field(default=None, ge=0, le=8760)
    max_age_days: int | None = Field(default=None, ge=0, le=3650)
    require_consent: bool | None = None
    limit: int | None = Field(default=None, ge=1, le=500)
    sender_email: EmailStr | None = None
    reply_to: EmailStr | None = None


class EmailSendPageRead(APIModel):
    """One page of the admin delivery log.

    ``pages`` is at least 1 so the UI has a stable page to show when the log is
    empty, and ``page`` is echoed back because the request may ask for a page
    past the end.
    """

    items: list[EmailSendRead]
    total: int
    page: int
    page_size: int
    pages: int


class MailingTrackingCountsRead(APIModel):
    """How far the provider's delivery events have moved our send rows."""

    sends: int = 0
    delivered: int = 0
    opened: int = 0
    clicked: int = 0
    bounced: int = 0
    complained: int = 0


class MailingTrackingDomainRead(APIModel):
    """The tracking switches on one Resend sending domain."""

    name: str
    status: str | None = None
    open_tracking: bool = False
    click_tracking: bool = False
    tracking_subdomain: str | None = None


class MailingTrackingWebhookRead(APIModel):
    endpoint: str
    status: str | None = None
    events: list[str] = []


class MailingTrackingRead(APIModel):
    """Why open/click events may not be reaching the delivery log.

    Open and click tracking is a per-domain switch inside Resend, so our own
    settings cannot prove it is on. When possible this endpoint asks Resend for
    the live domain and webhook configuration and turns that into a list of
    concrete ``issues`` an operator can fix.
    """

    provider: str
    resend_key_set: bool = False
    webhook_secret_set: bool = False
    live_check: bool = False
    detail: str | None = None
    domains: list[MailingTrackingDomainRead] = []
    webhooks: list[MailingTrackingWebhookRead] = []
    issues: list[str] = []
    counts: MailingTrackingCountsRead = MailingTrackingCountsRead()


class EmailSuppressionRead(APIModel):
    id: UUID
    # Deliberately ``str``, not ``EmailStr``: a suppression row records the
    # address the provider refused, and bounce reports include reserved domains
    # such as ``example.invalid`` (our own verification tests use one). Strict
    # validation rejected the whole list with a 500 because one stored address
    # could never be used for email anyway.
    email: str
    reason: str
    created_at: datetime


class AdminStatusUpdateRequest(BaseModel):
    is_active: bool


class AdminStoreUpdateRequest(BaseModel):
    """Platform-staff control of a store.

    Separate from ``AdminStatusUpdateRequest`` because a store has a moderation
    dimension the other entities do not: whether it may appear in the public
    directory. Both fields are optional so a caller can change one without
    restating the other.
    """

    is_active: bool | None = None
    listed_in_directory: bool | None = None


class ChmabaPayWebhookPayment(BaseModel):
    """Normalized ChmabaPay payment from a webhook ``data.payment`` block.

    Extra fields are ignored so the contract can evolve without 400s.
    """

    model_config = ConfigDict(extra="ignore")

    id: str
    status: str
    amount: Decimal | None = None
    currency: str = "USD"
    reference_id: str | None = None
    approved_at: datetime | None = None


class ChmabaPayWebhookData(BaseModel):
    model_config = ConfigDict(extra="ignore")

    payment: ChmabaPayWebhookPayment


class ChmabaPayWebhookEvent(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: str | None = None
    type: str | None = None
    created: datetime | None = None
    data: ChmabaPayWebhookData


RegisterResponse.model_rebuild()
TokenResponse.model_rebuild()
OrderRead.model_rebuild()


class QzSignRequest(BaseModel):
    """One QZ Tray request string to sign (see docs/native-printing.md)."""

    request: str


class QzSignRead(BaseModel):
    """The base64 RSA signature for a QZ request, plus the algorithm used."""

    signature: str
    algorithm: str = "SHA512"


# ---------------------------------------------------------------------------
# Storefront chat (customer <-> store)
# ---------------------------------------------------------------------------

CHAT_KINDS = ("text", "image", "video", "voice", "file", "order", "product")
# Video is the one attachment kind allowed a larger file; the rest stay at 5 MB.
MAX_CHAT_ATTACHMENT_BYTES = 25_000_000


class StoreChatAttachmentRead(APIModel):
    """The single attachment a chat message may carry."""

    url: str
    name: str | None = None
    content_type: str | None = None
    byte_size: int = 0
    duration_ms: int | None = None


class StoreChatReactionRead(APIModel):
    emoji: str
    count: int
    reacted: bool = False


class StoreChatOrderRead(APIModel):
    """The order an ``order`` message points at, enough to render a card."""

    id: UUID
    order_number: str
    status: str
    total: str
    currency_code: str
    # Lets the customer open their own order page from the card; the store
    # already has access to the order, so this is not a wider disclosure.
    public_token: str | None = None


class StoreChatProductRead(APIModel):
    """The product a ``product`` message points at, enough to render a card."""

    id: UUID
    name: str
    price: str
    currency_code: str
    image_url: str | None = None
    # Storefront path, e.g. /acme/main/product/<id>, so either client can link to it.
    url_path: str | None = None


class StoreChatReplyRead(APIModel):
    """The quoted message under a reply: enough to render the quote, no more."""

    id: UUID
    sender_type: str
    kind: str
    body: str | None = None
    attachment_name: str | None = None
    author_name: str | None = None


class StoreChatMessageRead(APIModel):
    id: UUID
    seq: int
    sender_type: str
    kind: str
    body: str | None = None
    attachment: StoreChatAttachmentRead | None = None
    order: StoreChatOrderRead | None = None
    product: StoreChatProductRead | None = None
    # The message this one quotes, summarised for the bubble. Null when it is a
    # normal message or the quoted row has since been removed.
    reply_to: StoreChatReplyRead | None = None
    reactions: list[StoreChatReactionRead] = Field(default_factory=list)
    # True when this is the viewer's own message and the other side has read the
    # thread since; the client renders it as "Seen".
    seen: bool = False
    # For the viewer's own messages: "sent", "delivered" or "seen". Null on the
    # other side's messages, where a receipt is meaningless to the reader.
    state: str | None = None
    # Who wrote it, from the *other* side's point of view: a shopper name for a
    # customer message, the replying staff member for a seller message. Null when
    # the sender cannot be named, so a client shows the bubble without a label.
    author_name: str | None = None
    created_at: datetime


class StoreChatConversationSummary(APIModel):
    """A conversation as it appears in a list.

    ``unread_count`` is from the viewer's side: the seller sees
    ``seller_unread_count``, a customer sees ``customer_unread_count``.
    """

    id: UUID
    status: str
    guest_name: str | None = None
    seller_label: str | None = None
    shopper_name: str | None = None
    # Who has taken the thread. Store-side only: blank to the customer.
    assigned_user_id: UUID | None = None
    assigned_user_name: str | None = None
    # How the store reaches this customer: a signed-in shopper's own contact, or
    # what an anonymous visitor typed. Seller-only: blanked on a customer-side read
    # like ``seller_label``, because the storefront never renders it. It is what
    # makes the seller's thread panel useful.
    contact_email: str | None = None
    contact_phone: str | None = None
    last_message_at: datetime | None = None
    last_message_preview: str | None = None
    last_message_author: str | None = None
    unread_count: int = 0
    store_name: str
    store_slug: str
    company_slug: str
    created_at: datetime


class StoreChatMediaRead(APIModel):
    """One attachment shared in a thread, for the inbox's media tabs.

    ``kind`` matches the message's kind (``image``/``video``/``voice``/``file``);
    ``seq`` and ``created_at`` let a client order and label the item without
    loading the message itself.
    """

    id: UUID
    seq: int
    kind: str
    attachment: StoreChatAttachmentRead
    created_at: datetime


class StoreChatLinkRead(APIModel):
    """A link found in a thread's text, for the inbox's links tab."""

    url: str
    seq: int
    created_at: datetime


class StoreChatThreadRead(StoreChatConversationSummary):
    messages: list[StoreChatMessageRead] = Field(default_factory=list)
    # Every order shared in the thread, newest first, independent of which message
    # page the client has fetched. Seller-facing; the customer sees the cards
    # inline in their own thread instead.
    orders: list[StoreChatOrderRead] = Field(default_factory=list)
    # Attachments and links shared in the thread, newest first, complete across
    # pagination like ``orders``. The client groups ``media`` into tabs by ``kind``;
    # a GIF is an image whose content type is ``image/gif``.
    media: list[StoreChatMediaRead] = Field(default_factory=list)
    links: list[StoreChatLinkRead] = Field(default_factory=list)
    # True when older messages exist above ``messages``; the inbox offers
    # "Load earlier" and asks again with ``before_seq``.
    has_more: bool = False
    # A store-side scratchpad; only present on the seller's thread read.
    internal_notes: str | None = None


class StoreChatSessionRead(APIModel):
    """What the storefront widget needs to resume a thread on load."""

    conversation: StoreChatConversationSummary | None = None
    visitor_token: str | None = None
    guest_name: str | None = None
    unread_count: int = 0
    messages: list[StoreChatMessageRead] = Field(default_factory=list)
    has_more: bool = False


class StoreChatSendRequest(BaseModel):
    """A message from either side.

    A ``text`` kind needs ``body``; the attachment kinds need
    ``attachment_url`` (produced by the chat upload endpoint).
    """

    kind: Literal["text", "image", "video", "voice", "file", "order", "product"] = "text"
    body: str | None = Field(default=None, max_length=2000)
    # Quote an earlier message in the same thread. Validated against the
    # conversation, so a guessed id from another thread is refused.
    reply_to_message_id: UUID | None = None
    attachment_url: str | None = Field(default=None, max_length=500)
    attachment_name: str | None = Field(default=None, max_length=255)
    attachment_content_type: str | None = Field(default=None, max_length=100)
    attachment_byte_size: int = Field(default=0, ge=0, le=MAX_CHAT_ATTACHMENT_BYTES)
    attachment_duration_ms: int | None = Field(default=None, ge=0, le=600_000)
    # Set only for kind="order": the order the card points at.
    order_id: UUID | None = None
    # Set only for kind="product": the product the card points at.
    product_id: UUID | None = None
    # Guest details, only honoured when the customer is not signed in.
    name: str | None = Field(default=None, max_length=120)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=40)


class StoreChatSendRead(APIModel):
    conversation: StoreChatConversationSummary
    message: StoreChatMessageRead
    # Echoed only on the customer endpoints, so a guest can keep the thread.
    visitor_token: str | None = None


class StoreChatReactionRequest(BaseModel):
    emoji: str = Field(min_length=1, max_length=16)


class StoreChatUploadRead(APIModel):
    url: str
    kind: Literal["image", "video", "voice", "file"]
    content_type: str | None = None
    byte_size: int
    original_filename: str | None = None


class StoreChatStatusRequest(BaseModel):
    status: Literal["open", "closed"]


class StoreChatConversationUpdateRequest(BaseModel):
    """A partial update from the inbox: close/reopen, and/or rename the thread.

    Both fields are optional so a rename does not have to restate the status.
    An empty ``seller_label`` clears the label.
    """

    status: Literal["open", "closed"] | None = None
    seller_label: str | None = Field(default=None, max_length=120)
    # Explicit null clears the claim; use exclude_unset on the server to tell
    # "clear it" from "not provided".
    assigned_user_id: UUID | None = None
    internal_notes: str | None = Field(default=None, max_length=2000)


class StoreChatUnreadRead(APIModel):
    unread: int = 0


class StoreChatAnalyticsRead(APIModel):
    """Conversation volume and reply speed, computed from existing rows."""

    days: int
    started: int = 0
    resolved: int = 0
    open: int = 0
    replied: int = 0
    # Share of the window's conversations the store answered, and how long the
    # first answer took (median, minutes). Null when there is nothing to measure.
    first_reply_rate: float | None = None
    median_first_reply_minutes: float | None = None


class StoreChatTypingRead(APIModel):
    """Whether the other side is typing right now."""

    typing: bool = False


class StoreChatCannedReplyRead(APIModel):
    id: UUID
    label: str
    body: str
    position: int


class StoreChatCannedReplyWrite(BaseModel):
    label: str = Field(min_length=1, max_length=60)
    body: str = Field(min_length=1, max_length=500)


class TelemetryUtmIn(BaseModel):
    source: str | None = Field(default=None, max_length=120)
    medium: str | None = Field(default=None, max_length=120)
    campaign: str | None = Field(default=None, max_length=120)
    content: str | None = Field(default=None, max_length=120)
    term: str | None = Field(default=None, max_length=120)


class TelemetrySessionIn(BaseModel):
    id: UUID
    anonymous_id: UUID
    started_at: datetime | None = None
    entry_route: str | None = Field(default=None, max_length=300)
    referrer_host: str | None = Field(default=None, max_length=200)
    utm: TelemetryUtmIn | None = None
    platform: str | None = Field(default=None, max_length=20)
    os: str | None = Field(default=None, max_length=60)
    browser: str | None = Field(default=None, max_length=60)
    device_type: str | None = Field(default=None, max_length=20)
    locale: str | None = Field(default=None, max_length=20)
    timezone: str | None = Field(default=None, max_length=60)


class TelemetryEventIn(BaseModel):
    id: UUID
    name: str = Field(min_length=1, max_length=80)
    occurred_at: datetime | None = None
    route: str | None = Field(default=None, max_length=300)
    route_key: str | None = Field(default=None, max_length=80)
    element_key: str | None = Field(default=None, max_length=120)
    duration_ms: int | None = Field(default=None, ge=0, le=86_400_000)
    props: dict[str, Any] = Field(default_factory=dict)


class TelemetryBatchIn(BaseModel):
    source: Literal["web", "storefront", "android", "ios"] = "web"
    app_version: str | None = Field(default=None, max_length=40)
    sent_at: datetime | None = None
    session: TelemetrySessionIn
    events: list[TelemetryEventIn] = Field(default_factory=list)


class TelemetryBatchRead(BaseModel):
    accepted: int
    dropped: int


class ExpenseCategoryRead(APIModel):
    id: UUID
    name: str
    is_active: bool
    expense_count: int = 0
    created_at: datetime


class ExpenseCategoryCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class ExpenseCategoryUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    is_active: bool | None = None


EXPENSE_STATUSES = ("draft", "pending", "posted", "rejected", "void")
EXPENSE_PAYMENT_METHODS = ("cash", "khqr", "bank", "card", "other")
EXPENSE_RECURRENCES = ("none", "weekly", "monthly", "quarterly", "yearly")


class ExpenseAllocationInput(BaseModel):
    store_id: UUID
    percent: Decimal = Field(gt=0, le=100, max_digits=5, decimal_places=2)


class ExpenseAllocationRead(APIModel):
    store_id: UUID
    store_name: str | None = None
    percent: Decimal


class ExpenseRead(APIModel):
    id: UUID
    store_id: UUID | None = None
    store_name: str | None = None
    # Set only on a company-wide expense split across stores.
    allocations: list[ExpenseAllocationRead] = Field(default_factory=list)
    category_id: UUID
    category_name: str
    spent_on: date
    amount: Decimal
    tax_amount: Decimal = Decimal("0.00")
    currency_code: str
    payee: str | None = None
    payment_method: str = "cash"
    reference: str | None = None
    note: str | None = None
    receipt_url: str | None = None
    status: str
    approval_request_id: UUID | None = None
    recurrence: str = "none"
    next_due_on: date | None = None
    recurrence_end_on: date | None = None
    source_expense_id: UUID | None = None
    created_by: UUID
    created_by_name: str | None = None
    approved_by: UUID | None = None
    approved_at: datetime | None = None
    voided_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ExpenseCreateRequest(BaseModel):
    spent_on: date
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    category_id: UUID
    store_id: UUID | None = None
    tax_amount: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2)
    payee: str | None = Field(default=None, max_length=180)
    payment_method: Literal["cash", "khqr", "bank", "card", "other"] = "cash"
    reference: str | None = Field(default=None, max_length=80)
    note: str | None = Field(default=None, max_length=500)
    receipt_url: str | None = Field(default=None, max_length=500)
    recurrence: Literal["none", "weekly", "monthly", "quarterly", "yearly"] = "none"
    recurrence_end_on: date | None = None
    # Optional split for a company-wide expense; percentages must sum to 100.
    allocations: list[ExpenseAllocationInput] | None = None
    # False saves a draft the merchant can finish later; True posts it now, or
    # sends it to the approval queue when the company policy asks for that.
    submit: bool = True

    @model_validator(mode="after")
    def _tax_within_amount(self):
        if self.tax_amount > self.amount:
            raise ValueError("tax_amount cannot be greater than amount")
        return self


class ExpenseUpdateRequest(BaseModel):
    spent_on: date | None = None
    amount: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    category_id: UUID | None = None
    tax_amount: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    payee: str | None = Field(default=None, max_length=180)
    payment_method: Literal["cash", "khqr", "bank", "card", "other"] | None = None
    reference: str | None = Field(default=None, max_length=80)
    note: str | None = Field(default=None, max_length=500)
    receipt_url: str | None = Field(default=None, max_length=500)
    recurrence: Literal["none", "weekly", "monthly", "quarterly", "yearly"] | None = None
    recurrence_end_on: date | None = None
    allocations: list[ExpenseAllocationInput] | None = None
    # Only meaningful for a draft/rejected row: submit it after saving.
    submit: bool = False

    @model_validator(mode="after")
    def _tax_within_amount(self):
        if self.amount is not None and self.tax_amount is not None and self.tax_amount > self.amount:
            raise ValueError("tax_amount cannot be greater than amount")
        return self


class ExpenseSummary(APIModel):
    posted_total: Decimal = Decimal("0.00")
    pending_total: Decimal = Decimal("0.00")
    draft_total: Decimal = Decimal("0.00")
    posted_count: int = 0
    pending_count: int = 0
    draft_count: int = 0
    count: int = 0


class ExpenseListRead(APIModel):
    items: list[ExpenseRead] = Field(default_factory=list)
    summary: ExpenseSummary = Field(default_factory=ExpenseSummary)
    has_more: bool = False


class ProfitLossPoint(APIModel):
    period: str
    label: str
    revenue: Decimal
    cost_of_goods: Decimal
    warranty_claims: Decimal = Decimal("0.00")
    warranty_supplier_credits: Decimal = Decimal("0.00")
    write_offs: Decimal = Decimal("0.00")
    expenses: Decimal
    accrued_bills: Decimal = Decimal("0.00")
    net_profit: Decimal


class ProfitLossCategoryRow(APIModel):
    category_id: UUID | None = None
    category_name: str
    amount: Decimal
    count: int = 0
    share_percent: float = 0.0


class ProfitLossVendorRow(APIModel):
    payee: str
    amount: Decimal
    count: int = 0


class ProfitLossMethodRow(APIModel):
    method: str
    amount: Decimal
    count: int = 0


class ProfitLossComparison(APIModel):
    from_date: date
    to_date: date
    revenue: Decimal
    cost_of_goods: Decimal
    gross_profit: Decimal
    warranty_claims: Decimal = Decimal("0.00")
    warranty_supplier_credits: Decimal = Decimal("0.00")
    write_offs: Decimal = Decimal("0.00")
    contribution_profit: Decimal = Decimal("0.00")
    expenses: Decimal
    accrued_bills: Decimal = Decimal("0.00")
    net_profit: Decimal


class ProfitLossReport(APIModel):
    from_date: date
    to_date: date
    currency_code: str
    gross_sales: Decimal
    refunds: Decimal
    # The exact sales bridge: gross_before_discounts - discounts + tax - refunds
    # = net_revenue. gross_sales stays the post-discount paid-order total.
    gross_before_discounts: Decimal = Decimal("0.00")
    discounts: Decimal = Decimal("0.00")
    tax: Decimal = Decimal("0.00")
    net_revenue: Decimal
    cost_of_goods: Decimal
    gross_profit: Decimal
    gross_margin_percent: float
    warranty_claims: Decimal = Decimal("0.00")
    warranty_supplier_credits: Decimal = Decimal("0.00")
    write_offs: Decimal = Decimal("0.00")
    contribution_profit: Decimal = Decimal("0.00")
    contribution_margin_percent: float = 0.0
    expenses_total: Decimal
    accrued_bills: Decimal = Decimal("0.00")
    accrued_bill_count: int = 0
    net_profit: Decimal
    net_margin_percent: float
    expense_count: int = 0
    by_category: list[ProfitLossCategoryRow] = Field(default_factory=list)
    by_vendor: list[ProfitLossVendorRow] = Field(default_factory=list)
    by_payment_method: list[ProfitLossMethodRow] = Field(default_factory=list)
    series: list[ProfitLossPoint] = Field(default_factory=list)
    series_granularity: Literal["day", "month"] = "day"
    previous: ProfitLossComparison | None = None

class ExpenseBudgetItem(BaseModel):
    category_id: UUID
    # Zero clears the budget for this category, which is why it is allowed.
    amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)


class ExpenseBudgetSetRequest(BaseModel):
    month: str = Field(min_length=7, max_length=7)
    items: list[ExpenseBudgetItem] = Field(default_factory=list)


class ExpenseBudgetRow(APIModel):
    category_id: UUID
    category_name: str
    amount: Decimal
    actual: Decimal
    # Budget minus actual: positive is money left, negative is overspent.
    variance: Decimal = Decimal("0.00")
    variance_percent: float = 0.0
    over_budget: bool = False
    is_active: bool = True


class ExpenseBudgetReport(APIModel):
    month: str
    from_date: date
    to_date: date
    currency_code: str
    total_budget: Decimal = Decimal("0.00")
    total_actual: Decimal = Decimal("0.00")
    unallocated_actual: Decimal = Decimal("0.00")
    over_budget: bool = False
    rows: list[ExpenseBudgetRow] = Field(default_factory=list)

class CashFlowPoint(APIModel):
    date: str
    cash_in: Decimal
    cash_out: Decimal
    net_cash: Decimal


class CashFlowComparison(APIModel):
    from_date: date
    to_date: date
    cash_sales: Decimal
    cash_refunds: Decimal
    cash_expenses: Decimal
    cash_buybacks: Decimal
    # Paid supplier bills that are already inside cash_expenses; surfaced so the
    # owner can see where supplier payments appear without double counting.
    cash_supplier_bills: Decimal = Decimal("0.00")
    cash_in: Decimal
    cash_out: Decimal
    net_cash: Decimal


class CashFlowReport(APIModel):
    from_date: date
    to_date: date
    currency_code: str
    cash_sales: Decimal
    cash_refunds: Decimal
    cash_expenses: Decimal
    cash_buybacks: Decimal
    cash_supplier_bills: Decimal = Decimal("0.00")
    cash_in: Decimal
    cash_out: Decimal
    net_cash: Decimal
    series: list[CashFlowPoint] = Field(default_factory=list)
    previous: CashFlowComparison | None = None

class ConsolidatedStoreProfitLoss(APIModel):
    store_id: UUID
    store_name: str
    currency_code: str
    revenue: Decimal
    cost_of_goods: Decimal
    gross_profit: Decimal
    warranty_claims: Decimal = Decimal("0.00")
    warranty_supplier_credits: Decimal = Decimal("0.00")
    write_offs: Decimal = Decimal("0.00")
    contribution_profit: Decimal = Decimal("0.00")
    expenses: Decimal
    accrued_bills: Decimal = Decimal("0.00")
    net_profit: Decimal


class ConsolidatedProfitLossReport(APIModel):
    from_date: date
    to_date: date
    base_currency_code: str
    stores_count: int
    revenue: Decimal
    cost_of_goods: Decimal
    gross_profit: Decimal
    warranty_claims: Decimal = Decimal("0.00")
    warranty_supplier_credits: Decimal = Decimal("0.00")
    write_offs: Decimal = Decimal("0.00")
    contribution_profit: Decimal = Decimal("0.00")
    store_expenses: Decimal = Decimal("0.00")
    company_expenses: Decimal = Decimal("0.00")
    expenses_total: Decimal = Decimal("0.00")
    accrued_bills: Decimal = Decimal("0.00")
    net_profit: Decimal
    per_store: list[ConsolidatedStoreProfitLoss] = Field(default_factory=list)

class SupplierBillCreateRequest(BaseModel):
    supplier_id: UUID | None = None
    vendor_name: str | None = Field(default=None, max_length=180)
    category_id: UUID
    invoice_number: str = Field(min_length=1, max_length=80)
    issued_on: date
    due_on: date
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    tax_amount: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=14, decimal_places=2)
    notes: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _dates_and_tax(self):
        if self.due_on < self.issued_on:
            raise ValueError("due_on cannot be before issued_on")
        if self.tax_amount > self.amount:
            raise ValueError("tax_amount cannot be greater than amount")
        return self


class SupplierBillUpdateRequest(BaseModel):
    vendor_name: str | None = Field(default=None, max_length=180)
    category_id: UUID | None = None
    invoice_number: str | None = Field(default=None, min_length=1, max_length=80)
    issued_on: date | None = None
    due_on: date | None = None
    amount: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    tax_amount: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    notes: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _tax_within_amount(self):
        if self.amount is not None and self.tax_amount is not None and self.tax_amount > self.amount:
            raise ValueError("tax_amount cannot be greater than amount")
        return self


class SupplierBillPayRequest(BaseModel):
    paid_on: date
    payment_method: Literal["cash", "khqr", "bank", "card", "other"] = "cash"
    reference: str | None = Field(default=None, max_length=80)


class SupplierBillRead(APIModel):
    id: UUID
    store_id: UUID
    store_name: str | None = None
    supplier_id: UUID | None = None
    vendor_name: str
    category_id: UUID
    category_name: str
    invoice_number: str
    issued_on: date
    due_on: date
    amount: Decimal
    tax_amount: Decimal = Decimal("0.00")
    currency_code: str
    status: str
    paid_on: date | None = None
    payment_method: str | None = None
    expense_id: UUID | None = None
    notes: str | None = None
    days_overdue: int = 0
    is_overdue: bool = False
    created_at: datetime


class BillAgingBucket(APIModel):
    label: str
    amount: Decimal
    count: int


class BillVendorRow(APIModel):
    vendor_name: str
    open_total: Decimal
    overdue_total: Decimal
    count: int


class BillsDueReport(APIModel):
    as_of_date: date
    horizon_days: int
    currency_code: str
    total_open: Decimal
    open_count: int
    total_overdue: Decimal
    overdue_count: int
    total_due_soon: Decimal
    due_soon_count: int
    aging: list[BillAgingBucket] = Field(default_factory=list)
    by_vendor: list[BillVendorRow] = Field(default_factory=list)
    bills: list[SupplierBillRead] = Field(default_factory=list)

class ConsolidatedStoreCashFlow(APIModel):
    store_id: UUID
    store_name: str
    currency_code: str
    cash_sales: Decimal = Decimal("0.00")
    cash_refunds: Decimal = Decimal("0.00")
    cash_expenses: Decimal = Decimal("0.00")
    cash_buybacks: Decimal = Decimal("0.00")
    cash_in: Decimal = Decimal("0.00")
    cash_out: Decimal = Decimal("0.00")
    net_cash: Decimal = Decimal("0.00")


class ConsolidatedCashFlowReport(APIModel):
    from_date: date
    to_date: date
    base_currency_code: str
    stores_count: int
    cash_sales: Decimal = Decimal("0.00")
    cash_refunds: Decimal = Decimal("0.00")
    cash_expenses: Decimal = Decimal("0.00")
    cash_buybacks: Decimal = Decimal("0.00")
    cash_in: Decimal = Decimal("0.00")
    cash_out: Decimal = Decimal("0.00")
    net_cash: Decimal = Decimal("0.00")
    per_store: list[ConsolidatedStoreCashFlow] = Field(default_factory=list)


# --- AI agent team (platform admin) ---

AgentKey = Literal["support", "activation", "leads", "sales", "manager"]
LeadStatus = Literal["new", "contacted", "replied", "demo", "won", "lost", "do_not_contact"]


class AgentSettings(APIModel):
    enabled: bool
    limit: int
    always: bool = False


class AgentTeamConfigRead(APIModel):
    agents: dict[str, AgentSettings]
    auto_reply: bool = False
    telegram_approvals: bool = False
    language: str
    areas: list[str]
    verticals: list[str]


class AgentSettingsUpdate(APIModel):
    enabled: bool | None = None
    limit: int | None = Field(default=None, ge=1, le=100)
    always: bool | None = None


class AgentTeamConfigUpdate(APIModel):
    agents: dict[AgentKey, AgentSettingsUpdate] | None = None
    auto_reply: bool | None = None
    telegram_approvals: bool | None = None
    language: Literal["km", "en", "both"] | None = None
    areas: list[str] | None = None
    verticals: list[str] | None = None


class AgentRunRead(APIModel):
    id: UUID
    agent: str
    trigger: str
    status: str
    summary: str | None = None
    stats: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime
    finished_at: datetime | None = None


class AgentAreaRead(APIModel):
    key: str
    label: str


class AgentTeamRead(APIModel):
    config: AgentTeamConfigRead
    areas: list[AgentAreaRead]
    ai_ready: bool
    google_ready: bool
    bot: SalesBotRead
    bot_waiting: int = 0
    # The operations group is configured, and this admin connected Telegram.
    group_ready: bool = False
    my_telegram_connected: bool = False
    worker_enabled: bool
    pending: dict[str, int]
    ready: int
    leads: dict[str, int]
    last_runs: dict[str, AgentRunRead]


class SalesLeadRead(APIModel):
    id: UUID
    name: str
    vertical: str
    area: str | None = None
    address: str | None = None
    phone: str | None = None
    telegram: str | None = None
    facebook: str | None = None
    website: str | None = None
    email: str | None = None
    source: str
    on_google: bool = False
    in_bot: bool = False
    bot_state: str | None = None
    needs_person: bool = False
    came_from: str | None = None
    last_shop_message_at: datetime | None = None
    email_consent_at: datetime | None = None
    email_clicked_at: datetime | None = None
    score: int
    score_reasons: list[str] = Field(default_factory=list)
    status: str
    notes: str | None = None
    contact_count: int
    last_contacted_at: datetime | None = None
    next_follow_up_at: datetime | None = None
    created_at: datetime


class SalesBotRead(APIModel):
    connected: bool
    enabled: bool
    username: str | None = None
    platform_bot_available: bool = False


class SalesBotUpdate(APIModel):
    # A new token connects the bot; an empty one removes it. Never returned.
    token: str | None = Field(default=None, max_length=200)
    # Reuse the server's own bot (TELEGRAM_BOT_TOKEN) instead of a new token.
    use_platform_bot: bool = False
    enabled: bool | None = None


class PublicSalesBotRead(APIModel):
    username: str | None = None


class ChannelRead(APIModel):
    channel: str
    ready: bool
    problem: str | None = None


class ChannelPostRead(APIModel):
    url: str


class TelegramLinkRead(APIModel):
    url: str | None = None
    connected: bool = False


class LeadMessageRead(APIModel):
    id: UUID
    author: str
    body: str
    created_at: datetime


class LeadMessageRequest(APIModel):
    body: str = Field(min_length=1, max_length=4000)


class LeadBotStateRequest(APIModel):
    state: Literal["active", "person"]


class LeadSeriesStep(APIModel):
    id: str = Field(max_length=20)
    day: int = Field(ge=0, le=60)
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=4000)


class LeadSeries(APIModel):
    enabled: bool
    steps: list[LeadSeriesStep]


class LeadSeriesRead(LeadSeries):
    agreed: int = 0
    sent: int = 0
    clicked: int = 0


class LeadSeriesPreviewRead(APIModel):
    subject: str
    html: str


class GoogleKeyUpdate(APIModel):
    key: str = Field(max_length=200)


class GooglePlaceRead(APIModel):
    """Live Google Maps details. Shown to a person, never stored."""

    name: str | None = None
    address: str | None = None
    phone: str | None = None
    mobile: bool = False
    website: str | None = None
    facebook: str | None = None
    maps_url: str | None = None
    closed: bool = False


class SalesLeadPageRead(APIModel):
    items: list[SalesLeadRead]
    total: int
    page: int
    pages: int


class SalesLeadCreateRequest(APIModel):
    name: str = Field(min_length=1, max_length=160)
    vertical: str = Field(default="general", max_length=20)
    area: str | None = Field(default=None, max_length=80)
    address: str | None = Field(default=None, max_length=300)
    phone: str | None = Field(default=None, max_length=80)
    telegram: str | None = Field(default=None, max_length=160)
    facebook: str | None = Field(default=None, max_length=300)
    website: str | None = Field(default=None, max_length=300)
    email: str | None = Field(default=None, max_length=320)
    notes: str | None = Field(default=None, max_length=4000)


class SalesLeadUpdateRequest(APIModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    vertical: str | None = Field(default=None, max_length=20)
    area: str | None = Field(default=None, max_length=80)
    address: str | None = Field(default=None, max_length=300)
    phone: str | None = Field(default=None, max_length=80)
    telegram: str | None = Field(default=None, max_length=160)
    facebook: str | None = Field(default=None, max_length=300)
    website: str | None = Field(default=None, max_length=300)
    email: str | None = Field(default=None, max_length=320)
    notes: str | None = Field(default=None, max_length=4000)
    status: LeadStatus | None = None
    # True only when the shop itself said yes to getting emails.
    email_consent: bool | None = None


class SalesLeadImportRequest(APIModel):
    text: str = Field(min_length=1, max_length=500_000)


class SalesLeadImportRead(APIModel):
    created: int
    skipped: int
    errors: list[str] = Field(default_factory=list)


class AgentActionRead(APIModel):
    id: UUID
    agent: str
    kind: str
    status: str
    channel: str
    title: str
    body: str
    reason: str | None = None
    evidence: list[str] = Field(default_factory=list)
    source: str
    company_id: UUID | None = None
    company_name: str | None = None
    recipient: str | None = None
    conversation_id: UUID | None = None
    lead: SalesLeadRead | None = None
    created_at: datetime
    decided_at: datetime | None = None
    sent_at: datetime | None = None


class AgentActionApproveRequest(APIModel):
    body: str | None = Field(default=None, max_length=4000)
