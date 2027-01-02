from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Date, DateTime, ForeignKey, Identity, Index, Integer, JSON, Numeric, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(160))
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_email_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    platform_role: Mapped[str | None] = mapped_column(String(30), nullable=True, index=True)
    google_sub: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True)
    # Private chat with the Chmaba Telegram bot, set when the merchant connects it.
    telegram_chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, unique=True)
    preferences: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    memberships: Mapped[list[Membership]] = relationship(back_populates="user", cascade="all, delete-orphan")


class AuthSession(Base):
    """A server-side sign-in session that backs the rotating refresh token.

    The access token only carries this row's id (``sid``); presenting a session
    id that is missing, expired or revoked fails authentication, which is what
    makes logout and remote revocation take effect immediately. Only the hash of
    the refresh token is stored, never the token itself.
    """

    __tablename__ = "auth_sessions"
    __table_args__ = (Index("ix_auth_sessions_user", "user_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"))
    refresh_token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    # The hash the previous rotation replaced. A presented token that matches
    # this (instead of the current one) is a replay: the session is revoked.
    previous_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    remember: Mapped[bool] = mapped_column(Boolean, default=False)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_used_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ShopperSession(Base):
    """A revocable shopper sign-in.

    The access token carries only this row's id (``sid``); presenting an id that
    is missing, expired or revoked fails authentication, which is what makes
    sign-out take effect at once instead of leaving a copied token usable until it
    expires. Only the hash of the (future) refresh token is stored, never a token.
    """

    __tablename__ = "shopper_sessions"
    __table_args__ = (Index("ix_shopper_sessions_shopper", "shopper_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    shopper_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("shopper_accounts.id", ondelete="CASCADE"))
    refresh_token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    # The hash the previous rotation replaced; a match here means the token was
    # replayed, and the rotating-refresh change will revoke the session for it.
    previous_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_used_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ShopperAccount(Base):
    """A customer identity, deliberately separate from staff ``User`` rows.

    The staff table drives memberships, plan seat counts, invitations and the
    platform-admin user list; putting customers in it would inflate plan usage and
    confuse staff administration. A shopper is platform-level: one account can buy
    from any store on Chmaba.
    """

    __tablename__ = "shopper_accounts"
    __table_args__ = (
        UniqueConstraint("google_sub", name="uq_shopper_google_sub"),
        UniqueConstraint("telegram_id", name="uq_shopper_telegram_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Nullable because Telegram supplies no address. A provider-only shopper is a
    # real account; it simply has no email until one is linked.
    email: Mapped[str | None] = mapped_column(String(320), unique=True, index=True, nullable=True)
    full_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # Providers are columns from the outset, so adding one is a code change rather
    # than a migration.
    google_sub: Mapped[str | None] = mapped_column(String(255), nullable=True)
    telegram_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_email_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    # Marketing is opt-in, separate from the account itself. The timestamp is the
    # record of when the choice was last made; an unsubscribe also lands on the
    # platform suppression list so a campaign cannot ignore it.
    marketing_opt_in: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    marketing_opt_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ShopperAddress(Base):
    """A saved delivery/pickup address belonging to one shopper."""

    __tablename__ = "shopper_addresses"
    __table_args__ = (Index("ix_shopper_address_shopper", "shopper_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    shopper_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("shopper_accounts.id", ondelete="CASCADE"), index=True)
    label: Mapped[str | None] = mapped_column(String(60), nullable=True)
    recipient_name: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    line1: Mapped[str] = mapped_column(String(200))
    line2: Mapped[str | None] = mapped_column(String(200), nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    state: Mapped[str | None] = mapped_column(String(120), nullable=True)
    postal_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    country: Mapped[str] = mapped_column(String(2), default="KH", server_default="KH")
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ShopperEmailCode(Base):
    """A one-time sign-in code for a shopper. Only the hash is stored, never the
    code, so a database read is not enough to sign in as somebody."""

    __tablename__ = "shopper_email_codes"
    __table_args__ = (Index("ix_shopper_email_code_shopper", "shopper_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    shopper_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("shopper_accounts.id", ondelete="CASCADE"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Company(Base):
    __tablename__ = "companies"
    __table_args__ = (UniqueConstraint("slug", name="uq_company_slug"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(180))
    # Public storefront identity: the first segment of ``<company>/<store>``.
    # Nullable so rows created before storefronts existed still work through the
    # legacy ``/order/<token>`` link.
    slug: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # Slugs this company used before a rename, so printed links keep resolving.
    previous_slugs: Mapped[list | None] = mapped_column(JSON, nullable=True)
    country: Mapped[str] = mapped_column(String(80), default="Cambodia")
    vertical: Mapped[str] = mapped_column(String(20), default="general")
    tax_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    default_currency_code: Mapped[str] = mapped_column(String(3), ForeignKey("currencies.code"), default="USD")
    aba_payway_link: Mapped[str | None] = mapped_column(String(255), nullable=True)
    aba_payway_status: Mapped[str] = mapped_column(String(20), default="none")
    # One link per currency, as the provider models it: {"USD": {"link": …, "status": …},
    # "KHR": {…}}. The two columns above remain the USD view while readers migrate, so
    # nothing breaks mid-rollout; they are dropped once every reader uses this map.
    aba_payway_links: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    chamabapay_store_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # Company-wide settings bag (approval policy and future controls).
    settings: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)

    @property
    def date_format(self) -> str:
        """Display date pattern chosen by the merchant. ``""`` = device default."""
        return (self.settings or {}).get("date_format") or ""

    @property
    def time_format(self) -> str:
        """Display time style (``12h``/``24h``). ``""`` = device default."""
        return (self.settings or {}).get("time_format") or ""

    @property
    def receipt_templates(self) -> dict:
        """Named sales receipt layouts shared by every store in the company."""
        value = (self.settings or {}).get("receipt_templates")
        return value if isinstance(value, dict) else {}

    @property
    def receipt_active_template(self) -> str:
        """Sales receipt layout currently selected, shared across the company."""
        value = (self.settings or {}).get("receipt_active_template")
        return value if isinstance(value, str) else ""

    @property
    def receipt_default_template(self) -> str:
        """Default sales receipt layout, shared across the company."""
        value = (self.settings or {}).get("receipt_default_template")
        return value if isinstance(value, str) else ""

    @property
    def receipt_preferences(self) -> dict:
        """Sales receipt design fields shared by every store in the company."""
        value = (self.settings or {}).get("receipt_preferences")
        return value if isinstance(value, dict) else {}

    @property
    def buyback_receipt_templates(self) -> dict:
        """Named buyback receipt layouts shared by every store in the company."""
        value = (self.settings or {}).get("buyback_receipt_templates")
        return value if isinstance(value, dict) else {}

    @property
    def buyback_receipt_active_template(self) -> str:
        """Buyback receipt layout currently selected, shared across the company."""
        value = (self.settings or {}).get("buyback_receipt_active_template")
        return value if isinstance(value, str) else ""

    @property
    def buyback_receipt_default_template(self) -> str:
        """Default buyback receipt layout, shared across the company."""
        value = (self.settings or {}).get("buyback_receipt_default_template")
        return value if isinstance(value, str) else ""

    @property
    def buyback_receipt_preferences(self) -> dict:
        """Buyback receipt design fields shared by every store in the company."""
        value = (self.settings or {}).get("buyback_receipt_preferences")
        return value if isinstance(value, dict) else {}
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    stores: Mapped[list[Store]] = relationship(back_populates="company", cascade="all, delete-orphan")
    memberships: Mapped[list[Membership]] = relationship(back_populates="company", cascade="all, delete-orphan")
    subscriptions: Mapped[list[Subscription]] = relationship(back_populates="company", cascade="all, delete-orphan")


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_log_created", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    actor_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    action: Mapped[str] = mapped_column(String(80))
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ApprovalRequest(Base):
    """A held action waiting for an owner or manager to approve it (Phase 2)."""

    __tablename__ = "approval_requests"
    __table_args__ = (Index("ix_approval_request_company_status", "company_id", "status"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    store_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="SET NULL"), nullable=True)
    action: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Everything needed to execute the action once it is approved.
    payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    requested_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Store(Base):
    __tablename__ = "stores"
    __table_args__ = (
        UniqueConstraint("company_id", "name", name="uq_store_company_name"),
        UniqueConstraint("company_id", "slug", name="uq_store_company_slug"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(180))
    # Public storefront identity: the second segment of ``<company>/<store>``.
    slug: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # Slugs this store used before a rename, so printed links keep resolving.
    previous_slugs: Mapped[list | None] = mapped_column(JSON, nullable=True)
    address: Mapped[str | None] = mapped_column(String(255), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # The public contact address for this location, as distinct from the company's.
    email: Mapped[str | None] = mapped_column(String(180), nullable=True)
    timezone: Mapped[str] = mapped_column(String(80), default="Asia/Phnom_Penh")
    currency_code: Mapped[str] = mapped_column(String(3), ForeignKey("currencies.code"), default="USD")
    service_tax_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("10.00"))
    preferences: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    aba_payway_link: Mapped[str | None] = mapped_column(String(255), nullable=True)
    aba_payway_status: Mapped[str] = mapped_column(String(20), default="none")
    # One link per currency, as the provider models it: {"USD": {"link": …, "status": …},
    # "KHR": {…}}. The two columns above remain the USD view while readers migrate, so
    # nothing breaks mid-rollout; they are dropped once every reader uses this map.
    aba_payway_links: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    chamabapay_store_id: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # Online ordering / QR-at-table: opt in and get a revocable public token.
    public_order_enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    public_order_token: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    # Public storefront branding: tagline, accent preset, logo, cover, banner,
    # hours, socials and policies. A small document, always read and written
    # whole, so it lives as JSON rather than a table.
    storefront: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # Explicit opt-in for the public directory. Separate from online ordering so a
    # store can take orders from a link it shared without being discoverable.
    listed_in_directory: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    @property
    def costing_method(self) -> str:
        method = (self.preferences or {}).get("costing_method", "wac")
        return method if method in ("fifo", "fefo", "wac") else "wac"

    company: Mapped[Company] = relationship(back_populates="stores")


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("company_id", "user_id", name="uq_membership_company_user"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(40), default="cashier")
    status: Mapped[str] = mapped_column(String(20), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    user: Mapped[User] = relationship(back_populates="memberships")
    company: Mapped[Company] = relationship(back_populates="memberships")


class MembershipStore(Base):
    __tablename__ = "membership_stores"

    membership_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("memberships.id", ondelete="CASCADE"), primary_key=True)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), primary_key=True)


class Role(Base):
    """A company-defined role.

    ``Membership.role`` stores this row's ``key`` (kept as a string so the many
    existing ``membership.role == "owner"`` checks keep working). Permissions are
    resolved from ``RolePermission`` for the member's role key.
    """

    __tablename__ = "roles"
    __table_args__ = (
        UniqueConstraint("company_id", "key", name="uq_role_company_key"),
        UniqueConstraint("company_id", "name", name="uq_role_company_name"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(60))
    name: Mapped[str] = mapped_column(String(80))
    is_system: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RolePermission(Base):
    __tablename__ = "role_permissions"

    role_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    permission: Mapped[str] = mapped_column(String(60), primary_key=True)


class Currency(Base):
    __tablename__ = "currencies"

    code: Mapped[str] = mapped_column(String(3), primary_key=True)
    name: Mapped[str] = mapped_column(String(80))
    symbol: Mapped[str] = mapped_column(String(8))
    decimal_places: Mapped[int] = mapped_column(Integer, default=2)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class CompanyCurrency(Base):
    __tablename__ = "company_currencies"

    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), primary_key=True)
    currency_code: Mapped[str] = mapped_column(String(3), ForeignKey("currencies.code", ondelete="CASCADE"), primary_key=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)


class ExchangeRate(Base):
    __tablename__ = "exchange_rates"
    __table_args__ = (
        UniqueConstraint("company_id", "base_currency_code", "quote_currency_code", "effective_from", name="uq_exchange_rate_effective"),
        Index("ix_exchange_rate_lookup", "company_id", "base_currency_code", "quote_currency_code", "effective_from"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    base_currency_code: Mapped[str] = mapped_column(String(3), ForeignKey("currencies.code"))
    quote_currency_code: Mapped[str] = mapped_column(String(3), ForeignKey("currencies.code"))
    rate: Mapped[Decimal] = mapped_column(Numeric(20, 8))
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Plan(Base):
    __tablename__ = "plans"

    code: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    monthly_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    max_stores: Mapped[int] = mapped_column(Integer)
    max_members: Mapped[int] = mapped_column(Integer)
    transaction_limit: Mapped[int] = mapped_column(Integer)
    description: Mapped[str | None] = mapped_column(String(255), nullable=True)
    capabilities: Mapped[dict] = mapped_column(JSON, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Subscription(Base):
    __tablename__ = "subscriptions"
    __table_args__ = (Index("ix_subscription_company_status", "company_id", "status"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    plan_code: Mapped[str] = mapped_column(String(20), ForeignKey("plans.code"))
    billing_cycle: Mapped[str] = mapped_column(String(20), default="monthly")
    status: Mapped[str] = mapped_column(String(20), default="active")
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scheduled_plan_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    scheduled_store_ids: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    scheduled_member_ids: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    paused_store_ids: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    paused_member_ids: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    # Terms purchased at checkout. Existing subscribers keep these until the
    # next renewal, so an admin price/limit edit only affects new purchases.
    plan_terms: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    capacity_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    company: Mapped[Company] = relationship(back_populates="subscriptions")
    plan: Mapped[Plan] = relationship()


class BillingReminder(Base):
    __tablename__ = "billing_reminders"
    __table_args__ = (UniqueConstraint("subscription_id", "days_before", name="uq_billing_reminder_subscription_days"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    subscription_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("subscriptions.id", ondelete="CASCADE"), index=True)
    days_before: Mapped[int] = mapped_column(Integer)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("company_id", "parent_id", "name", name="uq_category_company_parent_name"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    parent_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    parent: Mapped[Category | None] = relationship(remote_side=[id], back_populates="children")
    children: Mapped[list[Category]] = relationship(back_populates="parent", cascade="all")


class DiningArea(Base):
    """A named zone of a store's floor plan (Ground floor, Terrace, ...)."""

    __tablename__ = "dining_areas"
    __table_args__ = (UniqueConstraint("store_id", "name", name="uq_dining_area_store_name"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DiningTable(Base):
    """A physical table on the floor. ``status`` is denormalised for a fast floor
    render; whether the table is actually busy is owned by its open ticket (later
    phase)."""

    __tablename__ = "dining_tables"
    __table_args__ = (
        UniqueConstraint("store_id", "name", name="uq_dining_table_store_name"),
        Index("ix_dining_table_area", "area_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    area_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("dining_areas.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str] = mapped_column(String(40))
    seats: Mapped[int] = mapped_column(Integer, default=2)
    status: Mapped[str] = mapped_column(String(20), default="available")
    # Per-table token for the QR-at-table flow (nullable until generated).
    qr_token: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Reservation(Base):
    """A restaurant table booking, or a walk-in waitlist entry.

    ``kind`` is ``reservation`` (a time slot) or ``waitlist`` (walk-in, no time).
    ``status`` is one of: booked, waiting, seated, cancelled, no_show.
    """

    __tablename__ = "reservations"
    __table_args__ = (
        Index("ix_reservation_store_time", "store_id", "reserved_at"),
        Index("ix_reservation_store_status", "store_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="reservation", server_default="reservation")
    customer_name: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    party_size: Mapped[int] = mapped_column(Integer, default=2)
    reserved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=90, server_default="90")
    table_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("dining_tables.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="booked", server_default="booked")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = (Index("ix_customer_company_created", "company_id", "created_at"), Index("ix_customer_company_phone", "company_id", "phone"))

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    points: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    # The platform shopper behind this CRM row, when the customer has signed in.
    # Nullable: most customers never create an account, and a customer is still a
    # customer without one. SET NULL so removing a shopper never deletes the
    # merchant's own record of them.
    shopper_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("shopper_accounts.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (UniqueConstraint("company_id", "sku", name="uq_product_company_sku"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    category_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("categories.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str] = mapped_column(String(180))
    sku: Mapped[str] = mapped_column(String(80))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    image: Mapped[str | None] = mapped_column(String(500), nullable=True)
    barcode: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    brand: Mapped[str | None] = mapped_column(String(120), nullable=True)
    unit: Mapped[str] = mapped_column(String(20), default="each")
    track_inventory: Mapped[bool] = mapped_column(Boolean, default=True)
    track_serials: Mapped[bool] = mapped_column(Boolean, default=False)
    # Seeded demo rows created when a workspace is first set up so a merchant can
    # try a sale before entering their own catalogue. Excluded from "added a
    # product" counts (checklist, funnel) and never treated as a real item.
    is_sample: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    attributes: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    modifier_group_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("modifier_groups.id", ondelete="SET NULL"), nullable=True)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    cost_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    tax_rate: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    category: Mapped[Category | None] = relationship()


class InventoryBalance(Base):
    __tablename__ = "inventory_balances"

    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), primary_key=True)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), primary_key=True)
    on_hand: Mapped[Decimal] = mapped_column(Numeric(12, 3), default=Decimal("0"))
    reorder_point: Mapped[int] = mapped_column(Integer, default=10)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class StockMovement(Base):
    __tablename__ = "stock_movements"
    __table_args__ = (Index("ix_stock_movement_store_created", "store_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), index=True)
    variant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("product_variants.id", ondelete="SET NULL"), nullable=True, index=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    movement_type: Mapped[str] = mapped_column(String(30))
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reference_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # Per-unit cost basis for the movement. Set on costed inflows (restock,
    # opening balance, purchase receipt, transfer-in) so COGS can be frozen
    # onto the sale line instead of being re-derived from mutable catalog cost.
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ProductOption(Base):
    __tablename__ = "product_options"
    __table_args__ = (UniqueConstraint("product_id", "name", name="uq_product_option_product_name"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(60))
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    values: Mapped[list[ProductOptionValue]] = relationship(back_populates="option", cascade="all, delete-orphan")


class ProductOptionValue(Base):
    __tablename__ = "product_option_values"
    __table_args__ = (UniqueConstraint("option_id", "value", name="uq_product_option_value"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    option_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("product_options.id", ondelete="CASCADE"), index=True)
    value: Mapped[str] = mapped_column(String(80))
    position: Mapped[int] = mapped_column(Integer, default=0)

    option: Mapped[ProductOption] = relationship(back_populates="values")


class ProductVariant(Base):
    __tablename__ = "product_variants"
    __table_args__ = (UniqueConstraint("product_id", "sku", name="uq_variant_product_sku"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), index=True)
    sku: Mapped[str] = mapped_column(String(80))
    barcode: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(180))
    # Optional per-variant image; falls back to the parent product image in the UI.
    image: Mapped[str | None] = mapped_column(String(500), nullable=True)
    price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    cost_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    attributes: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class VariantInventoryBalance(Base):
    __tablename__ = "variant_inventory_balances"

    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), primary_key=True)
    variant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("product_variants.id", ondelete="CASCADE"), primary_key=True)
    on_hand: Mapped[Decimal] = mapped_column(Numeric(12, 3), default=Decimal("0"))
    reorder_point: Mapped[int] = mapped_column(Integer, default=10)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ProductSerial(Base):
    __tablename__ = "product_serials"
    __table_args__ = (
        UniqueConstraint("company_id", "serial_number", name="uq_serial_company_number"),
        Index("ix_product_serial_product", "product_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"))
    variant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("product_variants.id", ondelete="SET NULL"), nullable=True, index=True)
    store_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="SET NULL"), nullable=True, index=True)
    serial_number: Mapped[str] = mapped_column(String(120))
    imei: Mapped[str | None] = mapped_column(String(40), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="in_stock")
    cost_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    # Optional selling price frozen from the purchase order line so identical
    # variants bought at different costs can sell at different prices. Null means
    # the variant/product catalog price applies.
    selling_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    # Warranty the supplier gives the company; the clock starts when the unit is
    # received into stock.
    supplier_warranty_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    supplier_warranty_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Warranty the shop promises the customer; the clock only starts when the
    # unit is actually sold (``sold_at``).
    customer_warranty_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    customer_warranty_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Which date anchors the customer term. A replacement unit sold by a warranty
    # claim can be anchored on the exchange instead of the original purchase, so
    # a later edit of the months never silently re-anchors the clock. Null means
    # the ordinary sale date (``sold_at``).
    warranty_anchor_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sold_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Parts and labour capitalised into a unit the shop owns (typically a
    # warranty-returned unit being repaired for resale). Added to ``cost_price``
    # when the unit sells, so the resale's cost of goods is the repair only.
    refurb_cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    # A parked defective unit is not a loss yet; scrapping it is. The basis is
    # snapshotted when the unit is written off so later edits cannot move it.
    scrapped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    write_off_cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    # Per-unit condition for used / refurbished electronics. All nullable: serials
    # that pre-date this field, and non-electronics verticals, stay unassessed.
    condition_grade: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    battery_health: Mapped[int | None] = mapped_column(Integer, nullable=True)
    battery_cycle_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    condition_report: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True, index=True)
    purchase_order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("purchase_orders.id", ondelete="SET NULL"), nullable=True)
    graded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    graded_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    order_item_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("order_items.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    # Real photos of this exact unit. Used / refurbished devices are one-of-a-kind,
    # so these take precedence over the variant/product image where a unit is shown.
    photos: Mapped[list["ProductSerialPhoto"]] = relationship(order_by="ProductSerialPhoto.position", cascade="all, delete-orphan", lazy="selectin")


class ProductSerialPhoto(Base):
    """One photo of a specific serialized unit (many per unit)."""

    __tablename__ = "product_serial_photos"
    __table_args__ = (Index("ix_product_serial_photo_serial_position", "serial_id", "position"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    serial_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("product_serials.id", ondelete="CASCADE"), index=True)
    url: Mapped[str] = mapped_column(String(500))
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TradeIn(Base):
    """A customer device accepted into stock (docs/trade-in-plan.md).

    A trade-in is stock intake plus a credit: the device becomes a graded
    ``ProductSerial`` stocked at ``assessed_value``, and that value is applied to
    a sale as a ``trade_in`` tender.
    """

    __tablename__ = "trade_ins"
    __table_args__ = (Index("ix_trade_in_store_created", "store_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"))
    serial_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("product_serials.id", ondelete="SET NULL"), nullable=True)
    order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("orders.id", ondelete="SET NULL"), nullable=True, index=True)
    serial_number: Mapped[str] = mapped_column(String(120))
    imei: Mapped[str | None] = mapped_column(String(40), nullable=True)
    condition_grade: Mapped[str | None] = mapped_column(String(20), nullable=True)
    battery_health: Mapped[int | None] = mapped_column(Integer, nullable=True)
    condition_report: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    assessed_value: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    kind: Mapped[str] = mapped_column(String(20), default="trade_in")
    payout_method: Mapped[str | None] = mapped_column(String(30), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="accepted")
    serial_previous_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SerialConditionHistory(Base):
    """Append-only log of a unit's condition assessments.

    The current assessment is denormalised onto ``ProductSerial`` for fast reads;
    this table is the audit trail so a unit can be re-graded (e.g. after a
    battery swap) without losing its prior condition.
    """

    __tablename__ = "serial_condition_history"
    __table_args__ = (Index("ix_serial_condition_serial_graded", "serial_id", "graded_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    serial_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("product_serials.id", ondelete="CASCADE"), index=True)
    condition_grade: Mapped[str | None] = mapped_column(String(20), nullable=True)
    battery_health: Mapped[int | None] = mapped_column(Integer, nullable=True)
    battery_cycle_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    condition_report: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    graded_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    graded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SerialServiceTicket(Base):
    __tablename__ = "serial_service_tickets"
    __table_args__ = (Index("ix_serial_ticket_serial_created", "serial_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    serial_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("product_serials.id", ondelete="CASCADE"), index=True)
    store_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="SET NULL"), nullable=True)
    ticket_type: Mapped[str] = mapped_column(String(20), default="repair")
    status: Mapped[str] = mapped_column(String(20), default="open")
    summary: Mapped[str] = mapped_column(String(180))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    # How much of this ticket's cost has already been added to the unit's
    # ``refurb_cost``, so editing the cost twice never double-counts it.
    capitalized_cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class WarrantyClaim(Base):
    """A formal warranty claim on a sold serial (docs/warranty-claim-plan.md).

    Hangs off one ``ProductSerial`` and runs an explicit state machine; the
    append-only ``WarrantyClaimEvent`` log records every transition.
    """

    __tablename__ = "warranty_claims"
    __table_args__ = (Index("ix_warranty_claim_store_created", "store_id", "claimed_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    claim_number: Mapped[str] = mapped_column(String(32))
    serial_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("product_serials.id", ondelete="CASCADE"), index=True)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True)
    order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("orders.id", ondelete="SET NULL"), nullable=True)
    order_item_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("order_items.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="open")
    resolution: Mapped[str | None] = mapped_column(String(20), nullable=True)
    issue: Mapped[str] = mapped_column(String(180))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    replacement_serial_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("product_serials.id", ondelete="SET NULL"), nullable=True)
    refund_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("refunds.id", ondelete="SET NULL"), nullable=True)
    service_ticket_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("serial_service_tickets.id", ondelete="SET NULL"), nullable=True)
    claimed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # The day the customer actually walked out with the replacement unit. It is
    # not a sale date: the sale stays anchored on the original ``sold_at``.
    exchanged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # How the replacement's warranty was derived: ``carry_over`` keeps the
    # original expiry, ``reset`` starts a fresh term at ``exchanged_at``.
    warranty_policy: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # What the supplier reimbursed for this claim (an RMA credit or a free
    # replacement unit). Recognised when it is received, so the warranty expense
    # in the profit-and-loss is the net cost the shop bore.
    supplier_credit: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    supplier_credit_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Snapshot of the term granted, so the claim document stands on its own even
    # if the replacement unit is later resold and re-dated.
    warranty_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    events: Mapped[list[WarrantyClaimEvent]] = relationship(back_populates="claim", cascade="all, delete-orphan")


class WarrantyClaimEvent(Base):
    __tablename__ = "warranty_claim_events"
    __table_args__ = (Index("ix_warranty_claim_event_claim_created", "claim_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    claim_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("warranty_claims.id", ondelete="CASCADE"), index=True)
    from_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str] = mapped_column(String(20))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    claim: Mapped[WarrantyClaim] = relationship(back_populates="events")


class RepairOrder(Base):
    """A paid repair job for a customer's device (docs/repair-order-plan.md).

    The job is the spine: every quote line, status event and (later) invoice
    hangs off it. Money only moves through the invoice created at collection.
    """

    __tablename__ = "repair_orders"
    __table_args__ = (
        Index("ix_repair_order_store_status_created", "store_id", "status", "created_at"),
        UniqueConstraint("store_id", "job_number", name="uq_repair_order_store_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    job_number: Mapped[str] = mapped_column(String(32))
    customer_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("customers.id", ondelete="SET NULL"), nullable=True, index=True)
    serial_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("product_serials.id", ondelete="SET NULL"), nullable=True, index=True)
    serial_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    imei: Mapped[str | None] = mapped_column(String(40), nullable=True)
    device_description: Mapped[str] = mapped_column(String(180))
    accessories: Mapped[list | None] = mapped_column(JSON, nullable=True)
    issue: Mapped[str] = mapped_column(Text)
    diagnosis: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="intake")
    technician_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    quote_total: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    promised_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("orders.id", ondelete="SET NULL"), nullable=True)
    # A job for a unit the shop itself owns (in stock, returned or defective).
    # It is finished by returning the unit to stock with the part cost
    # capitalised into ``refurb_cost`` rather than invoicing a customer.
    shop_owned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Unguessable link for the customer's status page; generated when the job
    # exists and sent when the repair is ready.
    public_token: Mapped[str | None] = mapped_column(String(64), nullable=True)
    warranty_claim_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("warranty_claims.id", ondelete="SET NULL"), nullable=True)
    service_ticket_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("serial_service_tickets.id", ondelete="SET NULL"), nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    collected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    lines: Mapped[list["RepairOrderLine"]] = relationship(order_by="RepairOrderLine.created_at", cascade="all, delete-orphan", lazy="selectin")
    events: Mapped[list["RepairOrderEvent"]] = relationship(order_by="RepairOrderEvent.created_at", cascade="all, delete-orphan", lazy="selectin")


class RepairOrderLine(Base):
    """One quoted line: labour, a part from stock, or a fee."""

    __tablename__ = "repair_order_lines"
    __table_args__ = (Index("ix_repair_line_order", "repair_order_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    repair_order_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("repair_orders.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="labour")
    description: Mapped[str] = mapped_column(String(180))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), default=Decimal("1"))
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    product_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="SET NULL"), nullable=True)
    variant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("product_variants.id", ondelete="SET NULL"), nullable=True)
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    # The exact stock unit when the part product tracks serials; one serial per
    # unit, validated in stock when quoted and sold by the invoice at collect.
    serial_number: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # Held from the moment the repair starts: non-serial stock is drawn from its
    # balance and serial units flip to reserved, then released so the invoice at
    # collect (or cancel) puts the stock movement back in step.
    stock_reserved: Mapped[bool] = mapped_column(Boolean, default=False)
    stock_consumed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RepairOrderEvent(Base):
    __tablename__ = "repair_order_events"
    __table_args__ = (Index("ix_repair_event_order_created", "repair_order_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    repair_order_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("repair_orders.id", ondelete="CASCADE"), index=True)
    from_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str] = mapped_column(String(20))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ModifierGroup(Base):
    __tablename__ = "modifier_groups"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    min_select: Mapped[int] = mapped_column(Integer, default=0)
    max_select: Mapped[int] = mapped_column(Integer, default=1)
    is_required: Mapped[bool] = mapped_column(Boolean, default=False)
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    modifiers: Mapped[list[Modifier]] = relationship(back_populates="group", cascade="all, delete-orphan")


class Modifier(Base):
    __tablename__ = "modifiers"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    group_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("modifier_groups.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    price_delta: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    ingredient_product_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="SET NULL"), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    group: Mapped[ModifierGroup] = relationship(back_populates="modifiers")


class Combo(Base):
    """A named bundle of products sold for a single price (see docs/combos-plan.md).

    A combo is logical, not stocked: selling one deducts each component's
    inventory (like a recipe), never a combo balance.
    """

    __tablename__ = "combos"
    __table_args__ = (UniqueConstraint("company_id", "sku", name="uq_combo_company_sku"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(180))
    sku: Mapped[str | None] = mapped_column(String(80), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    image: Mapped[str | None] = mapped_column(String(500), nullable=True)
    price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    items: Mapped[list[ComboItem]] = relationship(back_populates="combo", cascade="all, delete-orphan")
    groups: Mapped[list[ComboGroup]] = relationship(back_populates="combo", cascade="all, delete-orphan")


class ComboItem(Base):
    __tablename__ = "combo_items"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    combo_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("combos.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"))
    variant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("product_variants.id", ondelete="SET NULL"), nullable=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), default=Decimal("1"))
    position: Mapped[int] = mapped_column(Integer, default=0)

    combo: Mapped[Combo] = relationship(back_populates="items")
    product: Mapped[Product] = relationship()
    variant: Mapped[ProductVariant | None] = relationship()


class ComboGroup(Base):
    """A choose-from-a-set group on a combo (docs/combos-choice-plan.md)."""

    __tablename__ = "combo_groups"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    combo_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("combos.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    min_select: Mapped[int] = mapped_column(Integer, default=1)
    max_select: Mapped[int] = mapped_column(Integer, default=1)
    is_required: Mapped[bool] = mapped_column(Boolean, default=True)
    position: Mapped[int] = mapped_column(Integer, default=0)

    combo: Mapped[Combo] = relationship(back_populates="groups")
    options: Mapped[list[ComboGroupOption]] = relationship(back_populates="group", cascade="all, delete-orphan")


class ComboGroupOption(Base):
    __tablename__ = "combo_group_options"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    group_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("combo_groups.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"))
    variant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("product_variants.id", ondelete="SET NULL"), nullable=True)
    price_delta: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    position: Mapped[int] = mapped_column(Integer, default=0)

    group: Mapped[ComboGroup] = relationship(back_populates="options")
    product: Mapped[Product] = relationship()
    variant: Mapped[ProductVariant | None] = relationship()


class ProductBatch(Base):
    __tablename__ = "product_batches"
    __table_args__ = (Index("ix_product_batch_product_expiry", "product_id", "expiry_date"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"))
    variant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("product_variants.id", ondelete="SET NULL"), nullable=True)
    store_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="SET NULL"), nullable=True, index=True)
    batch_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    quantity_on_hand: Mapped[Decimal] = mapped_column(Numeric(12, 3), default=Decimal("0"))
    cost_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    # Selling price override for this received stock lot. Null falls back to the
    # product/variant catalog price.
    selling_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class StoreSequence(Base):
    """Per-store document counters (sales orders, purchase orders, ...).

    Numbers are unique per store, so each branch gets a tidy contiguous run
    (e.g. CHM-000042) even though the same prefix exists at another store.
    """

    __tablename__ = "store_sequences"

    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), primary_key=True)
    scope: Mapped[str] = mapped_column(String(20), primary_key=True)
    next_value: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (Index("ix_order_store_created", "store_id", "created_at"), UniqueConstraint("store_id", "order_number", name="uq_order_store_number"))

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="RESTRICT"), index=True)
    # Nullable: an order placed on a store page has no staff user behind it, which is the
    # single reason online orders had to be parked as held tickets in the first place.
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)
    customer_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("customers.id", ondelete="RESTRICT"), nullable=True, index=True)
    order_number: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(25), default="payment_pending")
    customer_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    currency_code: Mapped[str] = mapped_column(String(3), ForeignKey("currencies.code"))
    # The rate from this order's currency to the company's base currency, frozen at
    # sale time. Reports translate with it, so editing or backfilling a rate later
    # cannot rewrite a past period. Null for orders that predate the column; those
    # fall back to the rate table.
    company_base_rate: Mapped[Decimal | None] = mapped_column(Numeric(20, 8), nullable=True)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    discount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    tax: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    tip: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    # Loyalty points redeemed at checkout (restored on a full refund).
    redeemed_points: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Points this sale actually awarded, frozen at completion so a later full
    # refund claws back exactly what was granted (and nothing when loyalty was
    # disabled by the plan). NULL means a pre-column order; refunds fall back to
    # the historical formula for those.
    loyalty_awarded: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Client-supplied idempotency key for offline sale replay (unique per store).
    client_order_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Where the sale came from: ``pos`` for a counter sale, ``online`` for one a shopper
    # placed on the store page. Reports read both the same way and tell them apart by this,
    # rather than by whether a staff user happens to be attached.
    source: Mapped[str] = mapped_column(String(20), default="pos", server_default="pos")
    # The token a shopper uses to follow their own online order. Unguessable, and the whole
    # of its authorisation - the same contract the held-ticket token had.
    public_token: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    # How the sale was fulfilled: dine_in | takeaway | delivery. Defaults to
    # takeaway so existing "pay and go" orders are unchanged.
    order_type: Mapped[str] = mapped_column(String(20), default="takeaway", server_default="takeaway")
    # The table a dine-in sale was served at, snapshotted so reports and
    # receipts survive a table rename or delete.
    table_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("dining_tables.id", ondelete="SET NULL"), nullable=True)
    # Reservation / deposit: a customer pays part of the total up front and
    # collects the goods later. When ``pickup_at`` is set the order is a
    # reservation; it stays open as ``pending_pickup`` until the balance is
    # collected. ``stock_held`` records that inventory was drawn off the shelf at
    # deposit time so collection must not draw it down a second time.
    pickup_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pickup_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reservation_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    stock_held: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    deposit: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), server_default="0.00")
    # Delivery dispatch: how an order with order_type=delivery is fulfilled.
    # ``delivery_status`` is none | pending | assigned | out_for_delivery |
    # delivered | failed; the rest capture the driver and drop-off details.
    delivery_status: Mapped[str] = mapped_column(String(20), default="none", server_default="none")
    driver_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    delivery_address: Mapped[str | None] = mapped_column(String(400), nullable=True)
    delivery_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # When the sale was actually keyed in. ``paid_at`` is the business date of the
    # sale and can be backdated, so a shift reconciles against this one instead:
    # a sale dated last Friday still belongs in the drawer that took the cash.
    recorded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    customer: Mapped[Customer | None] = relationship()
    items: Mapped[list[OrderItem]] = relationship(back_populates="order", cascade="all, delete-orphan")
    payments: Mapped[list[Payment]] = relationship(back_populates="order", cascade="all, delete-orphan")
    tenders: Mapped[list[OrderTender]] = relationship(back_populates="order", cascade="all, delete-orphan")
    refunds: Mapped[list[Refund]] = relationship(back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"))
    product_name: Mapped[str] = mapped_column(String(180))
    sku: Mapped[str] = mapped_column(String(80))
    variant_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("product_variants.id", ondelete="RESTRICT"), nullable=True)
    variant_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    attributes: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    modifiers: Mapped[list | None] = mapped_column(JSON, nullable=True)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    line_total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    # Per-unit cost frozen when the sale is fulfilled, so reports keep the
    # historical margin even if the catalog cost_price is edited later.
    cost_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    # Cosmetic grade of the sold unit(s), snapshotted at fulfilment so receipts
    # and margin-by-grade reporting stay stable if the serial is later re-graded.
    condition_grade: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # When this line is a combo, product_id points at the lead component and the
    # bundle's identity/components are snapshotted here. ``combo_components`` is
    # used to deplete and restore each component's stock.
    combo_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("combos.id", ondelete="SET NULL"), nullable=True, index=True)
    combo_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    combo_components: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # Dine-in routing, snapshotted at fulfilment: which seat ordered the line and
    # which course it belongs to. Null for retail/takeaway lines.
    seat: Mapped[int | None] = mapped_column(Integer, nullable=True)
    course: Mapped[str | None] = mapped_column(String(40), nullable=True)

    order: Mapped[Order] = relationship(back_populates="items")
    serials: Mapped[list["ProductSerial"]] = relationship(viewonly=True, lazy="selectin")


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (Index("ix_payment_external_id", "provider", "external_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20), default="pending")
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency_code: Mapped[str] = mapped_column(String(3), ForeignKey("currencies.code"))
    external_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reference_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    qr_string: Mapped[str | None] = mapped_column(Text, nullable=True)
    checkout_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    provider_metadata: Mapped[dict | None] = mapped_column("metadata", JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    order: Mapped[Order] = relationship(back_populates="payments")


class OrderTender(Base):
    __tablename__ = "order_tenders"
    __table_args__ = (Index("ix_order_tender_order", "order_id", "kind"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    order_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="payment")
    method: Mapped[str] = mapped_column(String(20), default="cash")
    currency_code: Mapped[str] = mapped_column(String(3), ForeignKey("currencies.code"))
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 8))
    base_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    exchange_rate: Mapped[Decimal] = mapped_column(Numeric(20, 8))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    order: Mapped[Order] = relationship(back_populates="tenders")


class HeldOrder(Base):
    __tablename__ = "held_orders"
    __table_args__ = (Index("ix_held_order_store_created", "store_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)
    # The order this ticket is the kitchen's docket for. Null for a cart a cashier parked,
    # which belongs to no sale until it is rung up.
    order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("orders.id", ondelete="SET NULL"), nullable=True, index=True)
    label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    items: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # Unguessable token letting a customer follow their own order. Deliberately
    # separate from the store's public token: a store address is meant to be
    # shared, an order's status is not, and one must not reveal the other. It is
    # also not the row id, which an enumerable public URL would leak.
    public_token: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    # The signed-in shopper who placed this order, if any. Guest checkout stays the
    # default, so this is null for most tickets - which is exactly why it is a
    # separate nullable link rather than a required customer.
    shopper_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("shopper_accounts.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # Parked carts carry the intended fulfilment too (see Order.order_type).
    order_type: Mapped[str] = mapped_column(String(20), default="takeaway", server_default="takeaway")
    # Open ticket: the table this cart serves, and its service state.
    table_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("dining_tables.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="open", server_default="open")
    # Where the ticket came from: pos | qr | online.
    source: Mapped[str] = mapped_column(String(20), default="pos", server_default="pos")
    customer_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Online/QR payment state (pay-at-counter leaves these at their defaults).
    payment_status: Mapped[str] = mapped_column(String(20), default="unpaid", server_default="unpaid")
    payment_provider: Mapped[str | None] = mapped_column(String(30), nullable=True)
    payment_external_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    payment_qr_string: Mapped[str | None] = mapped_column(Text, nullable=True)
    payment_checkout_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Refund(Base):
    __tablename__ = "refunds"
    __table_args__ = (Index("ix_refund_order_created", "order_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="RESTRICT"), index=True)
    order_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("orders.id", ondelete="CASCADE"), index=True)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"))
    method: Mapped[str] = mapped_column(String(20), default="cash")
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    currency_code: Mapped[str] = mapped_column(String(3), ForeignKey("currencies.code"))
    subtotal: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    tax: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    total: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    items: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # Per-tender split for a refund of a mixed sale: [{"method": "cash",
    # "amount": "230.00"}, {"method": "trade_in", "amount": "100.00"}].
    breakdown: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    order: Mapped[Order] = relationship(back_populates="refunds")


class BillingPayment(Base):
    __tablename__ = "billing_payments"
    __table_args__ = (UniqueConstraint("provider", "external_id", name="uq_billing_payment_provider_external"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    subscription_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("subscriptions.id", ondelete="CASCADE"), index=True)
    company_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True, nullable=True)
    provider: Mapped[str] = mapped_column(String(30), default="chamabapay")
    status: Mapped[str] = mapped_column(String(20), default="pending")
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency_code: Mapped[str] = mapped_column(String(3), default="USD")
    external_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reference_id: Mapped[str] = mapped_column(String(255), unique=True)
    # Immutable purchase snapshot, captured when the checkout is created so a
    # later plan/price change never rewrites what the customer bought.
    plan_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    billing_cycle: Mapped[str | None] = mapped_column(String(20), nullable=True)
    period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # What this checkout is expected to cover, computed at creation and shown in
    # the payment modal ("Covers <from> - <until>"). Display-only: the immutable
    # ``period_start``/``period_end`` above are set at fulfilment, when the real
    # boundary is known (an early renewal stacks after the current period).
    covers_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    covers_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    qr_string: Mapped[str | None] = mapped_column(Text, nullable=True)
    checkout_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    provider_metadata: Mapped[dict | None] = mapped_column("metadata", JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Set exactly once, under a row lock, when fulfillment has been applied.
    # The durable idempotency guard: replaying a webhook/poll is a no-op.
    fulfilled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SubscriptionCapacityAction(Base):
    """Audit trail of capacity pauses/restores forced by a plan's limits.

    Stores and staff are never deleted when a workspace drops to a smaller
    plan; they are paused. Each forced pause/restore is recorded here so the
    current paused set is reconstructable and reversible, independent of the
    JSON snapshot cached on ``Subscription``.
    """

    __tablename__ = "subscription_capacity_actions"
    __table_args__ = (
        Index("ix_capacity_action_company_created", "company_id", "created_at"),
        Index("ix_capacity_action_subscription_resource", "subscription_id", "resource_type", "resource_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    subscription_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("subscriptions.id", ondelete="CASCADE"), index=True)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    resource_type: Mapped[str] = mapped_column(String(20))
    resource_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    action: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    restored_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class BillingReceipt(Base):
    """Immutable customer receipt issued after a successful plan payment.

    Created exactly once by fulfillment (guarded by
    ``BillingPayment.fulfilled_at``) and never rewritten, so billing history and
    accounting survive later plan/price changes.
    """

    __tablename__ = "billing_receipts"
    __table_args__ = (Index("ix_billing_receipt_company_created", "company_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    receipt_number: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    subscription_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("subscriptions.id", ondelete="CASCADE"), index=True)
    billing_payment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("billing_payments.id", ondelete="CASCADE"), index=True)
    plan_code: Mapped[str] = mapped_column(String(20))
    billing_cycle: Mapped[str] = mapped_column(String(20))
    period_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    period_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency_code: Mapped[str] = mapped_column(String(3), default="USD")
    provider: Mapped[str] = mapped_column(String(30), default="chamabapay")
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)




class BillingRefund(Base):
    """A correction against a billing payment, recorded by support.

    Prepaid KHQR payments are non-refundable by policy; this exists so genuine
    billing errors can be corrected without mutating or deleting the original
    immutable ``BillingPayment``. Recording a refund never changes entitlement.
    """

    __tablename__ = "billing_refunds"
    __table_args__ = (Index("ix_billing_refund_company_created", "company_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    billing_payment_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("billing_payments.id", ondelete="CASCADE"), index=True)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    currency_code: Mapped[str] = mapped_column(String(3), default="USD")
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    provider_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    refunded_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    refunded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EmailVerificationToken(Base):
    __tablename__ = "email_verification_tokens"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Invitation(Base):
    __tablename__ = "invitations"
    __table_args__ = (Index("ix_invitation_email_company", "email", "company_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    email: Mapped[str] = mapped_column(String(320))
    role: Mapped[str] = mapped_column(String(40), default="cashier")
    store_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    invited_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Shift(Base):
    __tablename__ = "shifts"
    __table_args__ = (Index("ix_shift_store_opened", "store_id", "opened_at"), Index("ix_shift_user_status", "user_id", "status"))

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="open")
    opening_float: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sales_total: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    cash_received: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    cash_refunds: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    # Money that left the drawer without being a refund: an operating expense paid
    # in cash, and a buyback paid to the customer. Both reduce expected cash.
    cash_expenses: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    cash_buybacks: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    expected_cash: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    counted_cash: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    difference: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    orders_count: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notification_user_created", "user_id", "created_at"), Index("ix_notification_store_created", "store_id", "created_at"))

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str | None] = mapped_column(String(600), nullable=True)
    # Optional in-workspace destination, e.g. "billing?renew=pro&cycle=monthly".
    # Stored as a path relative to the workspace root (never an absolute URL) so
    # the client can resolve it against the signed-in account and refuse
    # anything that tries to leave the app.
    link: Mapped[str | None] = mapped_column(String(300), nullable=True)
    # Set for a store-chat notification, so reading the thread can clear it.
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("store_chat_conversations.id", ondelete="CASCADE"), nullable=True
    )
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class Supplier(Base):
    __tablename__ = "suppliers"
    __table_args__ = (Index("ix_supplier_company_name", "company_id", "name"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(180))
    contact_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (
        Index("ix_purchase_company_created", "company_id", "created_at"),
        Index("ix_purchase_store_status", "store_id", "status"),
        UniqueConstraint("store_id", "po_number", name="uq_purchase_order_store_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True, index=True)
    po_number: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(20), default="draft")
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    items: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"))
    ordered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ExpenseCategory(Base):
    """A merchant-owned bucket for operating costs (rent, wages, utilities...).

    Categories are company-wide rather than per-store: the same chart of
    expense accounts is what a profit-and-loss statement groups by, and a
    per-store copy would split one bill into several unrelated buckets.
    """

    __tablename__ = "expense_categories"
    __table_args__ = (UniqueConstraint("company_id", "name", name="uq_expense_category_company_name"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(80))
    # Archived rather than deleted once a category has history, so old expenses
    # keep their label instead of becoming "Uncategorized" in past reports.
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Expense(Base):
    """One operating cost, recorded against the month it belongs to.

    ``amount`` is the gross amount actually paid and ``tax_amount`` is the tax
    included in it, if the merchant tracked one. Only ``posted`` rows count in
    the profit-and-loss statement: ``draft`` and ``pending`` are waiting to be
    entered or approved, and ``rejected``/``void`` are kept for the audit trail.

    A null ``store_id`` is a company-wide cost (head-office rent, an accountant)
    and is included in every store's profit-and-loss view unless ``allocations``
    splits it across stores. Allocations are a list of ``{store_id, percent}``
    summing to 100; a store then sees only its percentage share, while the
    consolidated total still counts the cost once. Without allocations the old
    shared-cost behaviour remains. A purchase order is deliberately not an
    expense: stock is an asset until it is sold, at which point its cost enters
    the statement as cost of goods sold.
    """

    __tablename__ = "expenses"
    __table_args__ = (
        Index("ix_expense_company_spent", "company_id", "spent_on"),
        Index("ix_expense_store_status_spent", "store_id", "status", "spent_on"),
        Index("ix_expense_recurring_due", "next_due_on", postgresql_where=text("next_due_on IS NOT NULL")),
        # One generated occurrence per source and date. A worker that runs twice,
        # or two API workers racing, cannot post the same rent twice.
        Index("uq_expense_recurring_occurrence", "source_expense_id", "spent_on", unique=True, postgresql_where=text("source_expense_id IS NOT NULL")),
        CheckConstraint("amount >= 0", name="ck_expense_amount_non_negative"),
        CheckConstraint("tax_amount >= 0", name="ck_expense_tax_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    store_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="SET NULL"), nullable=True)
    # Only for a company-wide expense: [{"store_id": "...", "percent": "50.00"}]
    # summing to 100. Null keeps the shared "counted in every store" behaviour.
    allocations: Mapped[list | None] = mapped_column(JSON, nullable=True)
    category_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("expense_categories.id", ondelete="CASCADE"), index=True)
    spent_on: Mapped[date] = mapped_column(Date, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    currency_code: Mapped[str] = mapped_column(String(3), ForeignKey("currencies.code"))
    payee: Mapped[str | None] = mapped_column(String(180), nullable=True)
    payment_method: Mapped[str] = mapped_column(String(20), default="cash")
    reference: Mapped[str | None] = mapped_column(String(80), nullable=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    receipt_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="posted", index=True)
    approval_request_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("approval_requests.id", ondelete="SET NULL"), nullable=True)
    # "monthly" here means "every month on the same day as spent_on". The worker
    # clones a posted expense forward and advances next_due_on.
    recurrence: Mapped[str] = mapped_column(String(20), default="none")
    next_due_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    recurrence_end_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_expense_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("expenses.id", ondelete="SET NULL"), nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ExpenseBudget(Base):
    """A monthly spending limit for one expense category at one store.

    Budgets are deliberately monthly and store-scoped: "rent is $800 a month"
    is a plan the merchant sets per shop, while the actual figure comes from the
    posted expense ledger. A row with amount zero is removed rather than stored,
    so an empty budget is the same thing as no budget.
    """

    __tablename__ = "expense_budgets"
    __table_args__ = (
        UniqueConstraint("store_id", "category_id", "period_start", name="uq_expense_budget_target"),
        Index("ix_expense_budget_company_period", "company_id", "period_start"),
        CheckConstraint("amount >= 0", name="ck_expense_budget_amount_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    category_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("expense_categories.id", ondelete="CASCADE"), index=True)
    # Always the first day of the month: a budget is a whole-month plan, and this
    # keeps one row per category per month rather than one per chosen date.
    period_start: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    currency_code: Mapped[str] = mapped_column(String(3), ForeignKey("currencies.code"))
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class SupplierBill(Base):
    """A supplier invoice owed by the store, and its due date.

    A bill is a payable, not an expense: recording it does not touch profit and
    loss. Paying it creates exactly one posted expense (linked through
    ``expense_id``), dated on ``paid_on``, so the cost reaches profit and loss and
    the cash-flow statement on the day it was actually paid. Unpaid bills are
    commitments shown in the bills-due report; deleting a paid bill is refused,
    and the unique index stops one bill producing two expenses.
    """

    __tablename__ = "supplier_bills"
    __table_args__ = (
        Index("ix_supplier_bill_company_due", "company_id", "due_on"),
        Index("ix_supplier_bill_store_status_due", "store_id", "status", "due_on"),
        Index("uq_supplier_bill_expense", "expense_id", unique=True, postgresql_where=text("expense_id IS NOT NULL")),
        CheckConstraint("amount >= 0", name="ck_supplier_bill_amount_non_negative"),
        CheckConstraint("tax_amount >= 0", name="ck_supplier_bill_tax_non_negative"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    supplier_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True, index=True)
    # Snapshot of the vendor name, so a renamed or deleted supplier does not
    # rewrite an old invoice or its eventual expense row.
    vendor_name: Mapped[str] = mapped_column(String(180))
    category_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("expense_categories.id", ondelete="CASCADE"), index=True)
    invoice_number: Mapped[str] = mapped_column(String(80))
    issued_on: Mapped[date] = mapped_column(Date)
    due_on: Mapped[date] = mapped_column(Date)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"))
    currency_code: Mapped[str] = mapped_column(String(3), ForeignKey("currencies.code"))
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    paid_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    payment_method: Mapped[str | None] = mapped_column(String(20), nullable=True)
    expense_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("expenses.id", ondelete="SET NULL"), nullable=True)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_by: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class TenantAuditLog(Base):
    __tablename__ = "tenant_audit_logs"
    __table_args__ = (Index("ix_tenant_audit_company_created", "company_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    store_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="SET NULL"), nullable=True, index=True)
    actor_user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    actor_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    action: Mapped[str] = mapped_column(String(80))
    entity_type: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PlatformActivity(Base):
    """Platform-wide event stream fanned out to the operations Telegram group.

    Unlike ``AuditLog`` (admin actuations) and ``TenantAuditLog`` (a workspace's
    own trail), this is the cross-tenant feed: signups, logins, plan payments,
    sales, refunds, transfers and team changes. It also backs the daily digest
    aggregates, so every forwarded event is queryable after the fact.
    """

    __tablename__ = "platform_activities"
    __table_args__ = (
        Index("ix_platform_activity_created", "created_at"),
        Index("ix_platform_activity_type_created", "event_type", "created_at"),
        Index("ix_platform_activity_user_created", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    company_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="SET NULL"), nullable=True)
    store_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="SET NULL"), nullable=True)
    event_type: Mapped[str] = mapped_column(String(60), index=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PlatformSetting(Base):
    __tablename__ = "platform_settings"

    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class MediaAsset(Base):
    """A reusable image owned by one company (the media library).

    Files are stored content-addressed on disk; this row is the catalogue entry
    that lets the UI browse and reuse them. ``sha256`` is unique per company so
    identical bytes collapse to a single asset, and ``company_id`` keeps one
    tenant's library invisible to another.
    """

    __tablename__ = "media_assets"
    __table_args__ = (UniqueConstraint("company_id", "sha256", name="uq_media_asset_company_sha"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    sha256: Mapped[str] = mapped_column(String(64))
    url: Mapped[str] = mapped_column(String(500))
    content_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    byte_size: Mapped[int] = mapped_column(Integer, default=0)
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ContactCategory(Base):
    """A CRM grouping for platform contacts (lead, customer, partner...).

    Categories are editable reference data: deleting one keeps the contact but
    leaves it uncategorised (the foreign key is SET NULL), so a tidy-up never
    destroys an address someone imported.
    """

    __tablename__ = "contact_categories"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    color: Mapped[str] = mapped_column(String(20), default="violet")
    description: Mapped[str | None] = mapped_column(String(240), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Contact(Base):
    """A platform-level CRM contact, separate from merchant users and shoppers.

    These are people the team tracks for outreach - imported leads, partners,
    prospects - not accounts on the platform. ``email`` is the natural key so an
    import can update a known person instead of duplicating them.
    """

    __tablename__ = "contacts"
    __table_args__ = (
        Index("ix_contacts_created", "created_at"),
        Index("ix_contacts_category_created", "category_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    company: Mapped[str | None] = mapped_column(String(160), nullable=True)
    category_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("contact_categories.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # A contact and a platform account can be the same person; matching by email
    # lets the CRM mark a converted lead without merging two records.
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    consent_source: Mapped[str | None] = mapped_column(String(60), nullable=True)
    consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source: Mapped[str | None] = mapped_column(String(60), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    category: Mapped[ContactCategory | None] = relationship(lazy="joined")


class EmailTemplate(Base):
    """A reusable mailing draft: subject + HTML body written by a platform admin."""

    __tablename__ = "email_templates"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(160))
    subject: Mapped[str] = mapped_column(String(300))
    body_html: Mapped[str] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class MailingCampaign(Base):
    """One manual mailing, grouping the per-recipient ``email_sends`` rows.

    Without this a send is only visible as a flat list of recipients. The
    campaign keeps the copy that went out (for preview and reuse), the audience
    it targeted, and gives the delivery log something to group by. Drip sends
    and one-off tests have no campaign and keep ``campaign_id`` null.
    """

    __tablename__ = "mailing_campaigns"
    __table_args__ = (
        Index("ix_mailing_campaign_created", "created_at"),
        Index("ix_mailing_campaign_scheduled", "scheduled_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(160))
    subject: Mapped[str] = mapped_column(String(300))
    body_html: Mapped[str] = mapped_column(Text)
    template_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("email_templates.id", ondelete="SET NULL"), nullable=True)
    audience: Mapped[str] = mapped_column(String(60))
    audience_label: Mapped[str | None] = mapped_column(String(160), nullable=True)
    # The sender identity chosen when the campaign was composed. Null means the
    # platform default at send time (rows queued before this existed).
    from_address: Mapped[str | None] = mapped_column(String(320), nullable=True)
    from_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    reply_to: Mapped[str | None] = mapped_column(String(320), nullable=True)
    sent_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    recipient_count: Mapped[int] = mapped_column(Integer, default=0)
    # Scheduling: unresolved campaigns have no released_at yet; the worker fills
    # it when it queues the rows. canceled_at stops a scheduled campaign outright.
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    released_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    canceled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Audience options kept for a delayed release, when the list is resolved.
    min_age_hours: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_age_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    require_consent: Mapped[bool] = mapped_column(Boolean, default=False)
    send_limit: Mapped[int] = mapped_column(Integer, default=200)
    # Optional per-campaign quiet hours; null inherits the drip send window.
    send_window: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EmailSend(Base):
    """One mailing message: the outbox, the retry ledger and the delivery log.

    A row starts as ``queued`` and is drained by the send worker, which retries
    with backoff until ``sent`` or ``failed``. Test sends are written straight
    as ``sent``/``failed`` because they are delivered synchronously.

    ``status`` tracks the furthest delivery stage the provider has confirmed:
    ``sent`` (accepted by the relay) → ``delivered`` → ``opened`` → ``clicked``.
    ``bounced`` and ``complained`` are terminal failures. The provider's message
    id and per-stage timestamps come from Resend webhook events; SMTP reports
    none, so those rows never move past ``sent``.
    """

    __tablename__ = "email_sends"
    __table_args__ = (
        Index("ix_email_send_created", "created_at"),
        Index("ix_email_send_user", "user_id"),
        Index("ix_email_send_recipient", "recipient_email"),
        Index("ix_email_send_queue", "status", "next_attempt_at"),
        Index("ix_email_send_provider_message", "provider_message_id"),
        Index("ix_email_send_held_order", "held_order_id"),
        Index("ix_email_send_campaign", "campaign_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    template_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("email_templates.id", ondelete="SET NULL"), nullable=True)
    # Set for a manual campaign; null for drip sends and one-off tests.
    campaign_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("mailing_campaigns.id", ondelete="SET NULL"), nullable=True)
    # Set only for an online-order acknowledgement, which is the one place a guest's
    # address is recorded - the order itself deliberately does not keep it. This is
    # what lets a later sign-in attach those orders without storing PII twice.
    held_order_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("held_orders.id", ondelete="SET NULL"), nullable=True
    )
    # Set for billing notices so a payment only cancels that workspace's queued
    # reminders, even when the same owner belongs to several companies.
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=True, index=True
    )
    recipient_email: Mapped[str] = mapped_column(String(320))
    subject: Mapped[str] = mapped_column(String(300))
    body_html: Mapped[str] = mapped_column(Text)
    # Sender identity this exact message must use when the queue drains it.
    # Null rows inherit the platform default, which is how drip and
    # transactional mail keep working unchanged.
    from_address: Mapped[str | None] = mapped_column(String(320), nullable=True)
    from_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    reply_to: Mapped[str | None] = mapped_column(String(320), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="sent")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="manual")
    provider: Mapped[str | None] = mapped_column(String(30), nullable=True)
    provider_message_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    clicked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    clicked_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EmailClickEvent(Base):
    """One reported click on one link in a mailing.

    Resend reports every click, so a send can have several events even though
    ``email_sends.clicked_url`` keeps only the first URL for quick display.
    """

    __tablename__ = "email_click_events"
    __table_args__ = (
        Index("ix_email_click_send", "send_id"),
        Index("ix_email_click_campaign", "campaign_id"),
        Index("ix_email_click_time", "clicked_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    send_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("email_sends.id", ondelete="CASCADE"))
    campaign_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("mailing_campaigns.id", ondelete="SET NULL"), nullable=True)
    url: Mapped[str] = mapped_column(Text)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(400), nullable=True)
    clicked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EmailSuppression(Base):
    """An address that must never receive marketing mail (unsubscribe list)."""

    __tablename__ = "email_suppressions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    reason: Mapped[str] = mapped_column(String(60), default="unsubscribed")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MailingDripDelivery(Base):
    """One automated drip step delivered to one recipient.

    The recipient is either a platform user or an imported contact, never both;
    the unique (recipient, step) pair is the dedupe guard so a retried run never
    emails the same person the same step twice.
    """

    __tablename__ = "mailing_drip_deliveries"
    __table_args__ = (
        UniqueConstraint("user_id", "step_id", name="uq_mailing_drip_user_step"),
        UniqueConstraint("contact_id", "step_id", name="uq_mailing_drip_contact_step"),
        Index("ix_mailing_drip_step", "step_id"),
        CheckConstraint("(user_id IS NOT NULL) <> (contact_id IS NOT NULL)", name="ck_mailing_drip_one_recipient"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("contacts.id", ondelete="CASCADE"), nullable=True, index=True)
    step_id: Mapped[str] = mapped_column(String(60))
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SupportConversation(Base):
    """One support-chat thread, owned by a user within a company.

    Company and user are stored on the row (not just derived from the caller) so
    a thread stays scoped to its workspace and can be listed without joining.
    """

    __tablename__ = "support_conversations"
    __table_args__ = (Index("ix_support_conversation_user_updated", "user_id", "updated_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class SupportMessage(Base):
    """One turn in a support conversation (``user`` or ``assistant``)."""

    __tablename__ = "support_messages"
    __table_args__ = (Index("ix_support_message_conversation_created", "conversation_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("support_conversations.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    guide_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class HelpArticle(Base):
    """A DB-backed help article, so ops can edit help content without a deploy.

    Seeded from ``app/support_content.py`` at migration time; that module remains
    the fallback baseline if this table is empty. Bilingual text lives inline
    (``*_km``) rather than in a separate overlay like the static module.
    """

    __tablename__ = "help_articles"
    __table_args__ = (Index("ix_help_article_section_position", "section_id", "position"),)

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    section_id: Mapped[str] = mapped_column(String(80))
    section_title: Mapped[str] = mapped_column(String(160))
    section_title_km: Mapped[str | None] = mapped_column(String(160), nullable=True)
    section_blurb: Mapped[str] = mapped_column(String(300))
    section_blurb_km: Mapped[str | None] = mapped_column(String(300), nullable=True)
    title: Mapped[str] = mapped_column(String(200))
    title_km: Mapped[str | None] = mapped_column(String(200), nullable=True)
    steps: Mapped[list] = mapped_column(JSON)
    steps_km: Mapped[list | None] = mapped_column(JSON, nullable=True)
    tip: Mapped[str | None] = mapped_column(Text, nullable=True)
    tip_km: Mapped[str | None] = mapped_column(Text, nullable=True)
    verticals: Mapped[list] = mapped_column(JSON)
    roles: Mapped[list] = mapped_column(JSON)
    position: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)


class GuideCategory(Base):
    """A public User Guides category, such as Coffee shop.

    Categories are the top level of the public guides library
    (``/guides/<category-slug>``). A category can hold any number of guides and is
    managed from the platform admin panel, not by merchants.
    """

    __tablename__ = "guide_categories"
    __table_args__ = (Index("ix_guide_categories_position", "position"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    icon: Mapped[str] = mapped_column(String(40), default="Coffee")
    accent: Mapped[str] = mapped_column(String(20), default="#b46b3e")
    position: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class Guide(Base):
    """A long-form public guide, managed like a blog post by platform admins.

    ``status`` is the publishing workflow: ``draft`` is editable and invisible,
    ``published`` appears on the public site, and ``archived`` keeps the row for
    history but removes it from the library. Sections are stored as JSON so the
    admin editor can add, reorder and remove blocks without a schema migration.
    """

    __tablename__ = "guides"
    __table_args__ = (
        UniqueConstraint("category_id", "slug", name="uq_guide_category_slug"),
        Index("ix_guides_category_position", "category_id", "position"),
        Index("ix_guides_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("guide_categories.id", ondelete="CASCADE"), index=True
    )
    slug: Mapped[str] = mapped_column(String(160))
    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str] = mapped_column(String(500))
    group_title: Mapped[str] = mapped_column(String(80), default="Start here")
    level: Mapped[str] = mapped_column(String(20), default="beginner")
    estimated_minutes: Mapped[int] = mapped_column(Integer, default=10)
    hero_image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    intro: Mapped[str] = mapped_column(Text, default="")
    learning_points: Mapped[list] = mapped_column(JSON, default=list)
    requirements: Mapped[list] = mapped_column(JSON, default=list)
    sections: Mapped[list] = mapped_column(JSON, default=list)
    takeaways: Mapped[list] = mapped_column(JSON, default=list)
    seo_title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    seo_description: Mapped[str | None] = mapped_column(String(320), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    is_featured: Mapped[bool] = mapped_column(Boolean, default=False)
    position: Mapped[int] = mapped_column(Integer, default=0)
    view_count: Mapped[int] = mapped_column(Integer, default=0)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )


class SupportTicket(Base):
    """A merchant support request tracked from escalation to closure.

    Created when a merchant uses "Talk to a human"; the admin panel can mark it
    resolved, which notifies the merchant. The ``reference`` is the short code the
    merchant sees in the confirmation.
    """

    __tablename__ = "support_tickets"
    __table_args__ = (
        UniqueConstraint("reference", name="uq_support_ticket_reference"),
        Index("ix_support_ticket_company_created", "company_id", "created_at"),
        Index("ix_support_ticket_status_created", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    reference: Mapped[str] = mapped_column(String(20))
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    store_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="SET NULL"), nullable=True)
    question: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="open")
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SupportTicketMessage(Base):
    """One message in a support ticket thread (merchant, agent or system).

    The opening message lives on ``SupportTicket.question``; this table holds the
    back-and-forth plus a system note capturing the assistant context at creation.
    """

    __tablename__ = "support_ticket_messages"
    __table_args__ = (Index("ix_support_ticket_message_ticket_created", "ticket_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ticket_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("support_tickets.id", ondelete="CASCADE"), index=True)
    author_type: Mapped[str] = mapped_column(String(20), default="agent")
    author_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SupportTicketAttachment(Base):
    """A reference image attached to a support ticket or one of its messages.

    Rows start *unowned* (``ticket_id`` is NULL) while a merchant or agent is
    composing, then are claimed by the request/reply that references them. A
    claimed row with ``message_id`` NULL belongs to the opening question; a set
    ``message_id`` attaches the image to that thread message.
    """

    __tablename__ = "support_ticket_attachments"
    __table_args__ = (
        Index("ix_support_ticket_attachment_ticket_created", "ticket_id", "created_at"),
        Index("ix_support_ticket_attachment_message_id", "message_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ticket_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("support_tickets.id", ondelete="CASCADE"), nullable=True, index=True)
    message_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("support_ticket_messages.id", ondelete="CASCADE"), nullable=True, index=True)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    url: Mapped[str] = mapped_column(String(500))
    content_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    byte_size: Mapped[int] = mapped_column(Integer, default=0)
    original_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

class SupportChatConversation(Base):
    """One live support thread between a merchant workspace and the Chmaba team.

    It is deliberately shaped like ``StoreChatConversation``: the same unread
    counters, read/delivered stamps and ``last_message_*`` denormalisation, with a
    ``seq`` cursor on each message. That lets the support inbox reuse the proven
    SSE delivery model instead of inventing a second realtime mechanism.

    A thread starts in ``ai`` and is answered by the assistant. Asking for a human
    moves it to ``waiting``; an agent replying moves it to ``live``. Either side
    can then resolve it. ``store_id`` is nullable because a workspace may delete
    the store the thread was opened from, but the conversation must survive.
    """

    __tablename__ = "support_chat_conversations"
    __table_args__ = (
        UniqueConstraint("reference", name="uq_support_chat_conversation_reference"),
        Index("ix_support_chat_conversation_company_activity", "company_id", "last_message_at"),
        Index("ix_support_chat_conversation_status_activity", "status", "last_message_at"),
        Index("ix_support_chat_conversation_assigned", "assigned_admin_id", "last_message_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    reference: Mapped[str] = mapped_column(String(20))
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    store_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stores.id", ondelete="SET NULL"), nullable=True, index=True
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    subject: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # ai -> waiting -> live -> resolved/closed. A new merchant message on a
    # resolved thread reopens it (see ``append_message``).
    status: Mapped[str] = mapped_column(String(20), default="ai", server_default="ai")
    priority: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    assigned_admin_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    internal_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_message_preview: Mapped[str | None] = mapped_column(String(200), nullable=True)
    last_message_author: Mapped[str | None] = mapped_column(String(20), nullable=True)
    merchant_unread_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    agent_unread_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    merchant_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    agent_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    merchant_delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    agent_delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # When the ops group was last pinged about this thread, so a chatty merchant
    # produces one alert per unanswered burst rather than one per message.
    agent_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # True while the current burst is already alerted. An agent reply clears it,
    # so the merchant's next message pages the group again; further messages in
    # the same unanswered burst do not.
    agent_alert_pending: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    handoff_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class SupportChatMessage(Base):
    """One message in a live support thread.

    ``author_type`` is ``merchant``, ``assistant``, ``agent`` or ``system``.
    ``seq`` is a database identity used as the realtime cursor, exactly as in
    store chat, so a reconnecting stream misses nothing.
    """

    __tablename__ = "support_chat_messages"
    __table_args__ = (
        Index("ix_support_chat_message_conversation_created", "conversation_id", "created_at"),
        Index("ix_support_chat_message_conversation_seq", "conversation_id", "seq"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    seq: Mapped[int] = mapped_column(BigInteger, Identity(always=False), unique=True, index=True)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("support_chat_conversations.id", ondelete="CASCADE"), index=True
    )
    author_type: Mapped[str] = mapped_column(String(20))
    author_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    kind: Mapped[str] = mapped_column(String(20), default="text", server_default="text")
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    attachment_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    attachment_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    attachment_content_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    attachment_byte_size: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    guide_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)
    # A deleted message stays as a tombstone so both clients can render "This
    # message was deleted" in place without breaking the realtime seq cursor.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class StoreChatConversation(Base):
    """One storefront conversation between a customer and a store.

    A customer can be signed in (``shopper_id``) or anonymous. Anonymous visitors
    hold an unguessable ``visitor_token`` in their browser; that token is the
    whole authorisation for the thread, the same way ``HeldOrder.public_token``
    authorises an online order. The counter columns are denormalised so the
    storefront badge and the seller inbox badge are one cheap query instead of a
    count over every message.
    """

    __tablename__ = "store_chat_conversations"
    __table_args__ = (
        UniqueConstraint("visitor_token", name="uq_store_chat_visitor_token"),
        Index("ix_store_chat_conversation_store_activity", "store_id", "last_message_at"),
        Index("ix_store_chat_conversation_company_activity", "company_id", "last_message_at"),
        Index("ix_store_chat_conversation_shopper_store", "shopper_id", "store_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    shopper_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("shopper_accounts.id", ondelete="SET NULL"), nullable=True, index=True)
    visitor_token: Mapped[str] = mapped_column(String(64))
    guest_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    guest_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    guest_phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # A name the store gives the thread for its own benefit ("Table 4", "Dara -
    # blue shoes"). Internal only; the customer never sees it.
    seller_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # Who on the team has taken this thread, and a store-side scratchpad. Both
    # internal; the customer never sees either.
    assigned_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    internal_notes: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    # When the store was last emailed about this thread sitting unanswered, so a
    # repeated scan does not send the same alert twice.
    seller_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="open", server_default="open")
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_message_preview: Mapped[str | None] = mapped_column(String(200), nullable=True)
    last_message_author: Mapped[str | None] = mapped_column(String(20), nullable=True)
    seller_unread_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    customer_unread_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # When each side last read the thread, so the other side's last message can
    # show "Seen".
    seller_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    customer_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # When each side last fetched the thread, so the other side's message can show
    # a delivered tick before it is read.
    seller_delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    customer_delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # When the customer was last emailed that the store replied, so a burst of
    # replies sends one email rather than one per message.
    customer_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class StoreChatMessage(Base):
    """One message in a storefront conversation.

    ``seq`` is a database-generated identity used as the realtime cursor. It is
    monotonic within the table, so a stream resumes with ``after_seq`` without
    relying on timestamp ties. Attachment details live inline because a message
    carries at most one (an image, a file, or a voice note).
    """

    __tablename__ = "store_chat_messages"
    __table_args__ = (
        Index("ix_store_chat_message_conversation_created", "conversation_id", "created_at"),
        Index("ix_store_chat_message_conversation_seq", "conversation_id", "seq"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    seq: Mapped[int] = mapped_column(BigInteger, Identity(always=False), unique=True, index=True)
    conversation_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("store_chat_conversations.id", ondelete="CASCADE"), index=True)
    sender_type: Mapped[str] = mapped_column(String(20))
    sender_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    sender_shopper_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("shopper_accounts.id", ondelete="SET NULL"), nullable=True)
    kind: Mapped[str] = mapped_column(String(20), default="text", server_default="text")
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    attachment_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    attachment_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    attachment_content_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    attachment_byte_size: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    attachment_duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # The message this one quotes, if any. SET NULL keeps the reply readable when
    # the quoted message is removed; the client then simply has no quote block.
    reply_to_message_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("store_chat_messages.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # Set only for an ``order`` message: the order this card points at.
    order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("orders.id", ondelete="SET NULL"), nullable=True)
    # Set only for a ``product`` message: the product this card points at.
    product_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("products.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class StoreChatReaction(Base):
    """An emoji reaction to a chat message, one per side per emoji.

    ``reactor_type`` is ``customer`` or ``seller``: both sides are represented
    even when several staff share the seller inbox, so a reaction reads as "the
    store reacted" rather than as an individual member.
    """

    __tablename__ = "store_chat_reactions"
    __table_args__ = (
        UniqueConstraint("message_id", "reactor_type", "emoji", name="uq_store_chat_reaction"),
        Index("ix_store_chat_reaction_message", "message_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    message_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("store_chat_messages.id", ondelete="CASCADE"), index=True)
    reactor_type: Mapped[str] = mapped_column(String(20))
    reactor_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    reactor_shopper_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("shopper_accounts.id", ondelete="SET NULL"), nullable=True)
    emoji: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class StoreChatCannedReply(Base):
    """A reusable reply the store can drop into a chat thread.

    ``label`` is what the picker shows ("Delivery area"); ``body`` is what is
    inserted. Per store, because two shops under one company answer differently.
    """

    __tablename__ = "store_chat_canned_replies"
    __table_args__ = (Index("ix_store_chat_canned_store_position", "store_id", "position"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), index=True)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), index=True)
    label: Mapped[str] = mapped_column(String(60))
    body: Mapped[str] = mapped_column(String(500))
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class SystemHealthCheck(Base):
    """The current state of one platform dependency, rewritten by each sweep.

    One row per probe (database, KHQR checkout, outbound mail, ...) rather than
    one row per attempt: the admin page and the alerting rule only ever ask "is
    this healthy now, and for how long has it not been". History lives in
    ``SystemHealthEvent``.

    ``consecutive_failures`` is what keeps a single network blip from paging the
    operations chat; ``alerted_at`` is the cooldown that keeps a dependency that
    stays down from paging every sweep.
    """

    __tablename__ = "system_health_checks"

    name: Mapped[str] = mapped_column(String(60), primary_key=True)
    label: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(40), default="platform", server_default="platform")
    severity: Mapped[str] = mapped_column(String(20), default="warning", server_default="warning")
    # ok | degraded | down | skipped | unknown. ``skipped`` is a deliberate
    # no-op (mock payments, an optional integration nobody configured), which
    # must never read as a failure.
    status: Mapped[str] = mapped_column(String(20), default="unknown", server_default="unknown", index=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    alerted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    alert_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class SystemHealthEvent(Base):
    """An append-only record of a dependency changing state.

    Written only on a transition, so the log reads as an incident history
    ("KHQR checkout went down at 14:02, recovered at 14:09") rather than as a
    per-sweep heartbeat nobody can scan.
    """

    __tablename__ = "system_health_events"
    __table_args__ = (Index("ix_system_health_events_created", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    check_name: Mapped[str] = mapped_column(String(60), index=True)
    previous_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    status: Mapped[str] = mapped_column(String(20))
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AnalyticsSession(Base):
    """One client session on Chmaba, from first event to 30 minutes idle.

    Pre-signup behaviour has no ``user_id`` yet. When the person registers or
    signs in, the collector attaches the identity to the same row, so the
    anonymous landing can be joined to the account it became.
    """

    __tablename__ = "analytics_sessions"
    __table_args__ = (
        Index("ix_analytics_sessions_user_time", "user_id", "started_at"),
        Index("ix_analytics_sessions_company_time", "company_id", "started_at"),
        Index("ix_analytics_sessions_anon", "anonymous_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    anonymous_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id", ondelete="SET NULL"), nullable=True
    )
    store_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stores.id", ondelete="SET NULL"), nullable=True
    )
    source: Mapped[str] = mapped_column(String(20), default="web")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    entry_route: Mapped[str | None] = mapped_column(String(200), nullable=True)
    exit_route: Mapped[str | None] = mapped_column(String(200), nullable=True)
    referrer_host: Mapped[str | None] = mapped_column(String(200), nullable=True)
    utm_source: Mapped[str | None] = mapped_column(String(120), nullable=True)
    utm_medium: Mapped[str | None] = mapped_column(String(120), nullable=True)
    utm_campaign: Mapped[str | None] = mapped_column(String(120), nullable=True)
    utm_content: Mapped[str | None] = mapped_column(String(120), nullable=True)
    utm_term: Mapped[str | None] = mapped_column(String(120), nullable=True)
    app_version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    platform: Mapped[str | None] = mapped_column(String(20), nullable=True)
    os: Mapped[str | None] = mapped_column(String(60), nullable=True)
    browser: Mapped[str | None] = mapped_column(String(60), nullable=True)
    device_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    locale: Mapped[str | None] = mapped_column(String(20), nullable=True)
    timezone: Mapped[str | None] = mapped_column(String(60), nullable=True)
    # Platform staff and the platform's own addresses are excluded from product
    # funnels: a handful of internal sessions would be a large share of a small
    # dataset.
    is_internal: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    ip_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(400), nullable=True)


class AnalyticsEvent(Base):
    """One recorded event, range-partitioned by ``occurred_at``.

    Server milestones are written here too, with ``source='api'``; they are the
    authoritative numbers in the activation funnel because a browser can be
    closed, blocked or offline exactly when a merchant gives up.

    ``session_id`` is nullable on purpose: a webhook or a background job has no
    browser session, but its milestone still belongs in the funnel.
    """

    __tablename__ = "analytics_events"
    __table_args__ = (
        UniqueConstraint("event_id", "occurred_at", name="ux_analytics_events_event_id"),
        Index("ix_analytics_events_name_time", "name", "occurred_at"),
        Index("ix_analytics_events_session", "session_id", "occurred_at"),
        Index("ix_analytics_events_user_time", "user_id", "occurred_at"),
        Index("ix_analytics_events_company_time", "company_id", "occurred_at"),
        {"postgresql_partition_by": "RANGE (occurred_at)"},
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    event_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    session_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    anonymous_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    company_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("companies.id", ondelete="SET NULL"), nullable=True
    )
    store_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("stores.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(80))
    version: Mapped[int] = mapped_column(Integer, default=1)
    source: Mapped[str] = mapped_column(String(20), default="web")
    route: Mapped[str | None] = mapped_column(String(200), nullable=True)
    route_key: Mapped[str | None] = mapped_column(String(80), nullable=True)
    element_key: Mapped[str | None] = mapped_column(String(120), nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    properties: Mapped[dict] = mapped_column(JSON, default=dict)
    context: Mapped[dict] = mapped_column(JSON, default=dict)


class AnalyticsDailyRollup(Base):
    """Per-day aggregate so long-range charts never scan raw partitions.

    ``company_key`` is text (empty means platform-wide) rather than a nullable
    FK: the column is part of the primary key, and Postgres primary-key columns
    are implicitly NOT NULL.
    """

    __tablename__ = "analytics_daily_rollups"

    day: Mapped[date] = mapped_column(Date, primary_key=True)
    name: Mapped[str] = mapped_column(String(80), primary_key=True)
    route_key: Mapped[str] = mapped_column(String(80), primary_key=True, default="")
    source: Mapped[str] = mapped_column(String(20), primary_key=True, default="")
    company_key: Mapped[str] = mapped_column(String(40), primary_key=True, default="")
    events: Mapped[int] = mapped_column(BigInteger, default=0)
    sessions: Mapped[int] = mapped_column(BigInteger, default=0)
    users: Mapped[int] = mapped_column(BigInteger, default=0)
    p50_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    p95_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)


class AIInsight(Base):
    """One AI-generated artifact awaiting a human decision.

    The numbers in ``evidence``/``payload`` were computed by the analytics
    services, never by the model; the model only ranks and explains them. The
    validator verdict is stored beside the row so a fallback digest is never
    mistaken for a live model answer.
    """

    __tablename__ = "ai_insights"
    __table_args__ = (
        Index("ix_ai_insights_created_at", "created_at"),
        Index("ix_ai_insights_kind", "kind"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    kind: Mapped[str] = mapped_column(String(40))
    window_days: Mapped[int] = mapped_column(Integer)
    stage_key: Mapped[str | None] = mapped_column(String(80), nullable=True)
    title: Mapped[str] = mapped_column(Text)
    summary: Mapped[str] = mapped_column(Text)
    severity: Mapped[str] = mapped_column(String(20))
    confidence: Mapped[Decimal | None] = mapped_column(Numeric(3, 2), nullable=True)
    evidence: Mapped[list] = mapped_column(JSONB, default=list)
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    prompt_version: Mapped[str] = mapped_column(String(60))
    provider: Mapped[str | None] = mapped_column(String(40), nullable=True)
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    input_hash: Mapped[str] = mapped_column(String(64))
    validator: Mapped[str] = mapped_column(String(20))
    decision: Mapped[str | None] = mapped_column(String(20), nullable=True)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class AIRun(Base):
    """One provider call, logged whether or not it produced a usable answer."""

    __tablename__ = "ai_runs"
    __table_args__ = (Index("ix_ai_runs_created_at", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    insight_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ai_insights.id", ondelete="SET NULL"), nullable=True
    )
    prompt_version: Mapped[str] = mapped_column(String(60))
    provider: Mapped[str | None] = mapped_column(String(40), nullable=True)
    model: Mapped[str | None] = mapped_column(String(120), nullable=True)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 4), nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    outcome: Mapped[str] = mapped_column(String(30))


class ActivationExperiment(Base):
    """A proposed process change, created from an accepted step-review proposal.

    Always starts as ``draft``. Nothing in this table causes a traffic split, a
    copy change or a flag flip: it is the record a human works from, and the row
    keeps the insight that proposed it so a later result can be read beside the
    evidence that motivated it.
    """

    __tablename__ = "activation_experiments"
    __table_args__ = (
        Index("ix_activation_experiments_created_at", "created_at"),
        Index("ix_activation_experiments_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    hypothesis: Mapped[str] = mapped_column(Text)
    stage_key: Mapped[str] = mapped_column(String(80))
    primary_metric: Mapped[str] = mapped_column(String(80))
    guardrails: Mapped[list] = mapped_column(JSONB, default=list)
    variant: Mapped[dict] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    result: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    insight_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("ai_insights.id", ondelete="SET NULL"), nullable=True
    )


class SalesLead(Base):
    """A shop the platform team would like to win, before it has an account.

    Separate from ``Contact`` on purpose: a contact is keyed by email, and most
    Cambodian shops publish a phone number, a Telegram name or a Facebook page
    instead. ``source_ref`` identifies the row in its source (a Google
    place ID) so a repeated search never duplicates a shop.
    """

    __tablename__ = "sales_leads"
    __table_args__ = (
        UniqueConstraint("source_ref", name="uq_sales_lead_source_ref"),
        UniqueConstraint("telegram_chat_id", name="uq_sales_lead_telegram_chat"),
        Index("ix_sales_leads_status_score", "status", "score"),
        Index("ix_sales_leads_phone", "phone"),
        Index("ix_sales_leads_follow_up", "next_follow_up_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(160))
    vertical: Mapped[str] = mapped_column(String(20), default="general")
    area: Mapped[str | None] = mapped_column(String(80), nullable=True)
    address: Mapped[str | None] = mapped_column(String(300), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    telegram: Mapped[str | None] = mapped_column(String(160), nullable=True)
    facebook: Mapped[str | None] = mapped_column(String(300), nullable=True)
    website: Mapped[str | None] = mapped_column(String(300), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    source: Mapped[str] = mapped_column(String(40), default="manual")
    source_ref: Mapped[str | None] = mapped_column(String(300), nullable=True)
    score: Mapped[int] = mapped_column(Integer, default=0)
    score_reasons: Mapped[list] = mapped_column(JSONB, default=list)
    # new -> contacted -> replied -> demo -> won / lost, or do_not_contact.
    status: Mapped[str] = mapped_column(String(20), default="new")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    contact_count: Mapped[int] = mapped_column(Integer, default=0)
    last_contacted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_follow_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # --- Telegram bot. Set only after the shop pressed Start itself.
    telegram_chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    # active (the bot answers) | person (a teammate answers) | stopped
    bot_state: Mapped[str | None] = mapped_column(String(20), nullable=True)
    bot_language: Mapped[str | None] = mapped_column(String(8), nullable=True)
    bot_awaiting_email: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    needs_person: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    came_from: Mapped[str | None] = mapped_column(String(40), nullable=True)
    last_shop_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # --- Mailing. No lead is emailed without a recorded yes.
    email_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    email_consent_source: Mapped[str | None] = mapped_column(String(40), nullable=True)
    email_clicked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    contact_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("contacts.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class LeadMessage(Base):
    """One message between a shop and Chmaba in the Telegram bot."""

    __tablename__ = "lead_messages"
    __table_args__ = (Index("ix_lead_messages_lead_created", "lead_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    lead_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("sales_leads.id", ondelete="CASCADE"))
    author: Mapped[str] = mapped_column(String(10))  # shop | bot | team
    body: Mapped[str] = mapped_column(Text)
    author_user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class StoreEvent(Base):
    """A monotonic cursor of store data changes for the live refresh stream.

    Every successful mutating request against a data endpoint records one row.
    Open tills tail ``seq`` over SSE and refetch the affected data, so a change
    made on one device (receiving a purchase order, a sale, a catalog edit)
    reaches every other open page without a manual reload.
    """

    __tablename__ = "store_events"
    __table_args__ = (Index("ix_store_events_store_seq", "store_id", "seq"),)

    seq: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    store_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("stores.id", ondelete="CASCADE"), nullable=False, index=True)
    path: Mapped[str] = mapped_column(String(200), nullable=False)
    method: Mapped[str] = mapped_column(String(10), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TelegramUpdate(Base):
    """Update ids already handled, because Telegram retries a slow delivery."""

    __tablename__ = "telegram_updates"

    update_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class AgentAction(Base):
    """One thing an AI agent wants to say, waiting for a person to decide.

    Agents only ever insert ``pending`` rows. Nothing here reaches a merchant or
    a lead until a platform admin approves it. ``guard`` holds the facts the
    draft was written from, so an approval can be refused when they changed.
    """

    __tablename__ = "agent_actions"
    __table_args__ = (
        Index("ix_agent_actions_status_created", "status", "created_at"),
        Index("ix_agent_actions_agent_created", "agent", "created_at"),
        # Two workers must not queue the same draft twice.
        Index("uq_agent_actions_open_key", "dedupe_key", unique=True, postgresql_where=text("status IN ('pending', 'ready')")),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agent: Mapped[str] = mapped_column(String(20))
    kind: Mapped[str] = mapped_column(String(40))
    # pending -> sent (merchants) | ready -> sent (leads) | dismissed | expired
    status: Mapped[str] = mapped_column(String(20), default="pending")
    channel: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    evidence: Mapped[list] = mapped_column(JSONB, default=list)
    guard: Mapped[dict] = mapped_column(JSONB, default=dict)
    dedupe_key: Mapped[str] = mapped_column(String(160))
    source: Mapped[str] = mapped_column(String(20), default="ai")
    company_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("companies.id", ondelete="CASCADE"), nullable=True, index=True)
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("support_chat_conversations.id", ondelete="CASCADE"), nullable=True)
    lead_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("sales_leads.id", ondelete="CASCADE"), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decided_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # The operations group message for this draft, and the status it shows.
    telegram_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    telegram_status: Mapped[str | None] = mapped_column(String(20), nullable=True)


class AgentRun(Base):
    """One pass of one agent, kept so an idle or broken agent is visible."""

    __tablename__ = "agent_runs"
    __table_args__ = (Index("ix_agent_runs_agent_started", "agent", "started_at"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    agent: Mapped[str] = mapped_column(String(20))
    trigger: Mapped[str] = mapped_column(String(20), default="schedule")
    status: Mapped[str] = mapped_column(String(20), default="running")
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    stats: Mapped[dict] = mapped_column(JSONB, default=dict)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
